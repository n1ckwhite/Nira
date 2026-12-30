import gzip
import json
import logging
import sqlite3

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db.connection import connect
from app.db.migrate import migrate
from app.db.uow import unit_of_work
from app.integrations.llm.openrouter import OpenRouterProvider
from app.integrations.llm.provider import FakeProvider, LLMRequest, LLMResult, ProviderError
from app.integrations.llm.service import LLMService, RequestConflict
from app.main import create_app
from app.modules.communication.service import ConversationService
from app.modules.simulation.service import ScenarioService


@pytest.fixture
def path(tmp_path):
    path = Settings(tmp_path).database_path
    migrate(path)
    scenarios = ScenarioService(path)
    scenarios.instantiate({"preview": scenarios.preview()["preview"]})
    ConversationService(path).send(1, 1, "Проверим план?", "a" * 32)
    return path


def request(**changes):
    return LLMRequest(**(dict(request_id="b" * 32, purpose="reply", role="QA",
                              transcript_tail=("Проверим план?",), visible_context=("План",)) | changes))


def test_offline_restart_and_identity(path):
    service = create_app(Settings(path.parent)).state.llm
    result = service.generate(request())
    assert result == FakeProvider().generate(request())
    assert result.status == "succeeded" and "Офлайн" in result.text and not result.proposals
    restarted = LLMService(path)
    assert restarted.generate(request()) == result
    assert restarted.retry(request().request_id, 1) == result
    with pytest.raises(RequestConflict):
        restarted.generate(request(role="PM"))
    with connect(path) as db:
        assert db.execute("SELECT status,attempt FROM llm_requests").fetchall() == [("succeeded", 1)]
        assert db.execute("SELECT COUNT(*) FROM messages").fetchone() == (1,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_bounds_and_untrusted_output():
    for changes in [dict(role=" "), dict(summary="x\0"), dict(transcript_tail=("x",)*33),
                    dict(visible_context=("🚀"*4000,)*3), dict(response_schema="exec")]:
        with pytest.raises(ValidationError):
            request(**changes)
    with pytest.raises(ValidationError):
        LLMResult(status="succeeded", text="ok", provider_model="fake", proposals=[{"run": "sql"}])


def test_pending_outside_transaction_and_manual_recovery(path):
    class Interrupted(FakeProvider):
        def generate(self, data):
            with unit_of_work(path) as db:
                assert db.execute("SELECT status FROM llm_requests").fetchone() == ("pending",)
                assert db.execute("SELECT body FROM messages").fetchone() == ("Проверим план?",)
            assert LLMService(path).generate(data).status == "pending"
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        LLMService(path, Interrupted()).generate(request())
    restarted = LLMService(path)
    assert restarted.pending() == [(request().request_id, 1)]
    assert restarted.retry(request().request_id, 1).status == "succeeded"
    assert restarted.pending() == []
    with connect(path) as db:
        assert db.execute("SELECT attempt FROM llm_requests").fetchone() == (2,)


@pytest.mark.parametrize("error,code", [(TimeoutError("secret"), "timeout"),
                                        (ProviderError("rate_limit"), "rate_limit"),
                                        (RuntimeError("secret"), "provider_error"),
                                        ('{"secret":', "invalid_response")])
def test_failure_redaction_and_retry(path, caplog, error, code):
    class Broken(FakeProvider):
        def generate(self, data):
            if isinstance(error, Exception):
                raise error
            return error

    service = LLMService(path, Broken())
    result = service.generate(request())
    assert result.status == "failed" and result.error == code
    assert service.generate(request()) == result
    with connect(path) as db:
        assert "secret" not in repr(db.execute("SELECT * FROM llm_requests").fetchall())
    assert "secret" not in caplog.text
    assert LLMService(path).retry(request().request_id, 1).status == "succeeded"


@pytest.mark.parametrize("counter", ["input_tokens", "output_tokens"])
def test_oversized_usage_is_recoverable_after_restart(path, counter):
    class OversizedUsage(FakeProvider):
        def generate(self, data):
            usage = {"input_tokens": 1, "output_tokens": 1}
            usage[counter] = 10**4500
            return LLMResult(status="succeeded", provider_model=self.name, text="ok", usage=usage)

    data = request()
    result = LLMService(path, OversizedUsage()).generate(data)
    assert result.status == "failed" and result.error == "invalid_response"
    restarted = LLMService(path)
    assert restarted.lookup(data.request_id) == (1, result)
    assert restarted.generate(data) == result
    assert restarted.retry(data.request_id, 1).status == "succeeded"


def test_failed_commit_leaves_recoverable_request(path):
    with connect(path) as db:
        db.execute("""CREATE TRIGGER reject_result BEFORE UPDATE ON llm_requests
                      BEGIN SELECT RAISE(ABORT,'rollback'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        LLMService(path).generate(request())
    assert LLMService(path).pending() == [(request().request_id, 1)]


def test_late_result_cannot_replace_retry(path):
    class Late(FakeProvider):
        def generate(self, data):
            LLMService(path).retry(data.request_id, 1)
            return LLMResult(status="succeeded", provider_model="fake", text="Запоздалый ответ")

    result = LLMService(path, Late()).generate(request())
    assert result == FakeProvider().generate(request())
    assert LLMService(path).generate(request()) == result


def test_budget_blocks_provider_and_retry_uses_saved_snapshot(path):
    class Unexpected(FakeProvider):
        def generate(self, data):
            pytest.fail("Context exceeds configured budget")

    service = LLMService(path, Unexpected(), max_bytes=100)
    assert service.generate(request()).error == "context_limit"
    assert service.retry(request().request_id, 1).error == "context_limit"
    assert LLMService(path).retry(request().request_id, 1).error == "context_limit"
    assert LLMService(path).retry(request().request_id, 2) == FakeProvider().generate(request())


def test_no_implicit_provider_switch(path):
    class External(FakeProvider):
        name = "openrouter"

    LLMService(path).generate(request())
    with pytest.raises(RequestConflict):
        LLMService(path, External()).retry(request().request_id, 1)
    assert create_app(Settings(path.parent, "dummy")).state.llm.provider.name == "openrouter"


def test_saved_dm_and_delivery_are_idempotent(path):
    dm = ConversationService(path)
    for _ in range(2):
        dm.send(1, 1, "Проверим план?", "a" * 32)
        transcript = dm.inbox(1, 1)["messages"]
        data = request(transcript_tail=(transcript[0]["body"],))
        result = LLMService(path).generate(data)
        dm.receive(1, 1, 1, result.text, data.request_id)
    assert [m["body"] for m in dm.inbox(1, 1)["messages"]] == ["Проверим план?", result.text]
    assert LLMService(path).lookup(data.request_id) == (1, result)


def test_retry_rejects_mismatched_snapshot(path):
    service = LLMService(path, max_bytes=1)
    service.generate(request())
    with connect(path) as db:
        db.execute("UPDATE llm_requests SET request_json=?", (request(role="PM").model_dump_json(),))
    with pytest.raises(RequestConflict):
        LLMService(path).retry(request().request_id, 1)


def completion():
    return {"model": "example/free-model", "usage": {"prompt_tokens": 15, "completion_tokens": 4},
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "Готово"}}]}


def test_openrouter_retry_and_restart(path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", " dummy-secret ")
    monkeypatch.setenv("NIRA_DATA_DIR", str(path.parent))
    monkeypatch.setenv("OPENROUTER_MAX_RETRY_AFTER", "3")
    configured = create_app().state.llm
    assert configured.provider.max_retry_after == 3
    assert isinstance(configured.provider, OpenRouterProvider)
    assert "dummy-secret" not in repr(configured.provider)
    calls, waits = [], []

    def respond(req):
        with unit_of_work(path) as db:
            assert db.execute("SELECT status FROM llm_requests").fetchone() == ("pending",)
        calls.append(req)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json=completion())

    provider = OpenRouterProvider("dummy-secret", transport=httpx.MockTransport(respond), sleep=waits.append)
    data = request()
    result = LLMService(path, provider).generate(data)
    assert result.text == "Готово" and result.provider_model == "example/free-model"
    assert (result.usage.input_tokens, result.usage.output_tokens) == (15, 4)
    assert configured.lookup(data.request_id) == (1, result)
    assert waits == [2] and len(calls) == 2
    for req in calls:
        assert req.method == "POST" and str(req.url) == "https://openrouter.ai/api/v1/chat/completions"
        assert req.headers["authorization"] == "Bearer dummy-secret"
        assert 0 < req.extensions["timeout"]["read"] <= 60
        body = json.loads(req.content)
        assert body["model"] == "openrouter/free" and body["max_tokens"] > 0
        system, user = body["messages"]
        assert system["role"] == "system" and data.transcript_tail[0] not in system["content"]
        assert user["role"] == "user" and json.loads(user["content"])["transcript_tail"] == list(data.transcript_tail)
        assert data.request_id.encode() not in req.content and b"dummy-secret" not in req.content


@pytest.mark.parametrize("status,expected,count", [
    (401, "unauthorized", 1), (403, "unauthorized", 1), (302, "provider_error", 1),
    (429, "rate_limit", 2), (503, "unavailable", 2), (408, "timeout", 1),
    (None, "timeout", 1), (200, "invalid_response", 1), (501, "unavailable", 1),
])
def test_openrouter_errors_are_bounded_and_private(path, caplog, status, expected, count):
    calls = []

    def respond(req):
        calls.append(req)
        if status is None:
            raise httpx.ReadTimeout("dummy-secret")
        return httpx.Response(status, text="dummy-secret", headers={"Location": "https://example.org"})

    provider = OpenRouterProvider("dummy-secret", transport=httpx.MockTransport(respond), sleep=lambda _: None)
    result = LLMService(path, provider).generate(request())
    assert result.error == expected and len(calls) == count
    with connect(path) as db:
        assert "dummy-secret" not in repr(db.execute("SELECT * FROM llm_requests").fetchall())
    assert "dummy-secret" not in caplog.text


@pytest.mark.parametrize("change", [
    {"error": {"code": 401}}, {"choices": []}, {"model": None},
    {"usage": {"prompt_tokens": -1, "completion_tokens": 2}},
    {"choices": [{"finish_reason": "length", "message": {"role": "assistant", "content": "cut"}}]},
    {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "x"*4001}}]},
])
def test_openrouter_rejects_bad_completion(path, change):
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=completion() | change))
    result = LLMService(path, OpenRouterProvider("key", transport=transport)).generate(request())
    assert result.error == "invalid_response"


def test_openrouter_does_not_retry_before_long_delay(path):
    def respond(req):
        return httpx.Response(503, headers={"Retry-After": "6"})

    provider = OpenRouterProvider("key", transport=httpx.MockTransport(respond),
                                  max_retry_after=5, sleep=lambda _: pytest.fail("Retry too early"))
    assert LLMService(path, provider).generate(request()).error == "unavailable"


@pytest.mark.parametrize("variable,value", [
    ("OPENROUTER_BASE_URL", "https://example.org/api/v1"),
    ("OPENROUTER_MODEL", "paid/model"),
    ("OPENROUTER_MAX_RETRY_AFTER", "61"),
])
def test_openrouter_restricts_environment(monkeypatch, variable, value):
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy-secret")
    monkeypatch.setenv(variable, value)
    with pytest.raises(ValueError) as error:
        create_app()
    assert "dummy-secret" not in str(error.value)
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert isinstance(create_app().state.llm.provider, FakeProvider)


@pytest.mark.parametrize("kind", ["oversized", "echo", "tool"])
def test_openrouter_rejects_unsafe_response(path, kind):
    def respond(req):
        data = completion()
        message = data["choices"][0]["message"]
        if kind == "oversized":
            data["padding"] = "x" * 131072
        elif kind == "echo":
            message["content"] = "Bearer dummy-secret"
        else:
            message["tool_calls"] = [{"name": "execute"}]
        return httpx.Response(200, json=data)

    provider = OpenRouterProvider("dummy-secret", transport=httpx.MockTransport(respond))
    assert LLMService(path, provider).generate(request()).error == "invalid_response"
    with connect(path) as db:
        assert "dummy-secret" not in repr(db.execute("SELECT * FROM llm_requests").fetchall())


def test_openrouter_keeps_reason_phrase_out_of_httpx_log(path, caplog):
    def respond(req):
        return httpx.Response(401, extensions={"reason_phrase": b"Bearer dummy-secret"})

    provider = OpenRouterProvider("dummy-secret", transport=httpx.MockTransport(respond))
    with caplog.at_level(logging.INFO, logger="httpx"):
        assert LLMService(path, provider).generate(request()).error == "unauthorized"
        logging.getLogger("httpx").info("unrelated log entry")
    assert "unrelated log entry" in caplog.text
    assert "dummy-secret" not in caplog.text


def test_openrouter_rejects_gzip_before_reading_body(path):
    compressed = gzip.compress(b" " * (2**21))
    reads = []

    class CompressedBody(httpx.SyncByteStream):
        def __iter__(self):
            reads.append(True)
            yield compressed

    def respond(req):
        return httpx.Response(200, headers={"Content-Encoding": "gzip"}, stream=CompressedBody())

    provider = OpenRouterProvider("dummy-secret", transport=httpx.MockTransport(respond))
    assert LLMService(path, provider).generate(request()).error == "invalid_response"
    assert not reads


@pytest.mark.parametrize("extra", [0, 1])
def test_openrouter_limits_raw_stream_at_128_kib(path, extra):
    data = json.dumps(completion()).encode()

    class Body(httpx.SyncByteStream):
        def __iter__(self):
            yield data
            yield b" " * (131072 - len(data) + extra)
            if extra:
                pytest.fail("Read beyond the response limit")

    def respond(req):
        return httpx.Response(200, headers={"Content-Encoding": "identity"}, stream=Body())

    provider = OpenRouterProvider("dummy-secret", transport=httpx.MockTransport(respond))
    result = LLMService(path, provider).generate(request())
    if extra:
        assert result.error == "invalid_response"
    else:
        assert result.text == "Готово"
