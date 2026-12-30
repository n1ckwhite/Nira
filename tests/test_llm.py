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


def test_scoped_replies_with_bounded_history(path):
    from app.modules.communication.replies import ReplyService

    dm = ConversationService(path)
    dm.send(1, 2, "Чужой диалог", "c"*32)
    with connect(path) as db:
        db.execute("UPDATE domain_events SET virtual_date='2032-05-10' WHERE event_type='message.sent' AND id=(SELECT event_id FROM messages WHERE command_id=?)", ("a"*32,))
        db.execute("UPDATE employees SET persona='Любит схемы' WHERE id=1")
        db.execute("UPDATE issues SET title='Своя задача' WHERE id=1")
        db.execute("UPDATE issues SET title='Чужая задача' WHERE id=2")
        db.execute("UPDATE issues SET title='Будущая задача',start_date='2032-05-10' WHERE id=3")
        for issue, employee in [(1, 1), (2, 2), (3, 1)]:
            db.execute("INSERT INTO issue_stages VALUES (1,1,?,'in_progress',?,60,60,100)", (issue, employee))
    replies = ReplyService(LLMService(path))
    cid = dm.send(1, 1, "Статус?", "d"*32, provider="fake")
    replies.run(cid, "d"*32)
    with connect(path) as db:
        snapshot = db.execute("SELECT request_json FROM llm_requests").fetchone()[0]
        assert "Любит схемы" in snapshot and "Своя задача" in snapshot
        assert all(text not in snapshot for text in ["Проверим план?", "Чужой диалог", "Чужая задача", "Будущая задача"])
    for i in range(12):
        dm.send(1, 1, "🚀"*4000, f"{i:032x}")
    dm.send(1, 1, "Последний вопрос", "e"*32, provider="fake")
    replies.run(cid, "e"*32)
    with connect(path) as db:
        snapshot = db.execute("SELECT request_json FROM llm_requests ORDER BY rowid DESC").fetchone()[0]
        assert len(snapshot.encode()) <= 32768 and json.loads(snapshot)["summary"]
        assert "Последний вопрос" in snapshot
        assert db.execute("SELECT COUNT(*) FROM messages").fetchone() == (18,)


def test_late_meeting_answer_after_close(path):
    from app.modules.communication.meetings import MeetingService
    from app.modules.communication.replies import ReplyService

    meeting = MeetingService(path)
    mid = meeting.create(1, [1, 2], dict(title="План", agenda="Объём", minutes=30,
                                         day="2032-05-03", start="09:00", expected_version=5))
    meeting.send(mid, dict(body="Что дальше?", command_id="b"*32), provider="fake")

    class CloseDuringReply(FakeProvider):
        def generate(self, data):
            meeting.update(mid, "close", dict(expected_version=2, minutes_text="Итог", decisions=""))
            return super().generate(data)

    replies = ReplyService(LLMService(path, CloseDuringReply()))
    replies.run(mid, "b"*32)
    assert meeting.page(mid)["meeting"]["state"] == "closed"
    assert len(meeting.page(mid)["messages"]) == 1
    assert replies.status(mid) is None


def test_meeting_resumes_interrupted_round_without_private_tasks(path):
    from app.modules.communication.meetings import MeetingService
    from app.modules.communication.replies import ReplyService

    meeting = MeetingService(path)
    with connect(path) as db:
        db.execute("UPDATE employees SET role='Customer' WHERE id=2")
        db.execute("UPDATE issues SET title='Внутренняя задача' WHERE id=1")
        db.execute("INSERT INTO issue_stages VALUES (1,1,1,'in_progress',1,60,60,100)")
    mid = meeting.create(1, [1, 2, 3], dict(title="План", agenda="Объём", minutes=30,
                                            day="2032-05-03", start="09:00", expected_version=5))
    meeting.send(mid, dict(body="Что дальше?", command_id="b"*32), provider="fake")

    class InterruptSecond(FakeProvider):
        def generate(self, data):
            if data.role == "Customer":
                raise KeyboardInterrupt
            return super().generate(data)

    with pytest.raises(KeyboardInterrupt):
        ReplyService(LLMService(path, InterruptSecond())).run(mid, "b"*32)
    restarted = ReplyService(LLMService(path))
    status = restarted.status(mid)
    assert status["state"] == "pending" and status["attempt"] == 1
    restarted.retry(mid, {"request_id": status["request_id"], "attempt": "1"}, meeting=True)
    assert restarted.status(mid) is None
    assert [m["speaker"] for m in meeting.page(mid)["messages"]] == [0, 1, 2, 3]
    with connect(path) as db:
        snapshots = db.execute("SELECT request_json,attempt FROM llm_requests ORDER BY rowid").fetchall()
        assert [row[1] for row in snapshots] == [1, 2, 1]
        assert "Внутренняя задача" not in repr(snapshots)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_saved_answer_delivered_once_after_rollback(path):
    from app.modules.communication.replies import ReplyService

    cid = ConversationService(path).send(1, 1, "Статус?", "b"*32, provider="fake")
    with connect(path) as db:
        db.execute("""CREATE TRIGGER reject_delivery BEFORE INSERT ON messages
                      BEGIN SELECT RAISE(ABORT,'rollback'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        ReplyService(LLMService(path)).run(cid, "b"*32)
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM domain_events WHERE event_type='message.sent'").fetchone() == (2,)
        db.execute("DROP TRIGGER reject_delivery")
    restarted = ReplyService(LLMService(path))
    status = restarted.status(cid)
    assert status["state"] == "succeeded"
    restarted.retry(cid, {"request_id": status["request_id"], "attempt": "1"}, meeting=False)
    assert restarted.status(cid) is None
    with connect(path) as db:
        assert db.execute("SELECT attempt FROM llm_requests").fetchall() == [(1,)]
        assert db.execute("SELECT speaker FROM messages ORDER BY seq").fetchall() == [(0,), (0,), (1,)]


@pytest.mark.parametrize("stage", ["failed", "in_flight", "saved"])
def test_reply_rechecks_visibility(path, stage):
    from app.modules.communication.meetings import MeetingService
    from app.modules.communication.replies import ReplyService
    from app.modules.projects.service import StaleVersion

    with connect(path) as db:
        db.execute("UPDATE issues SET title='Внутренняя задача' WHERE id=1")
        db.execute("INSERT INTO issue_stages VALUES (1,1,1,'in_progress',1,60,60,100)")

    def restrict():
        with connect(path) as db:
            db.execute("UPDATE employees SET role='Customer' WHERE id=?", (1 if stage == "failed" else 2,))

    calls = []

    class PrivateReply(FakeProvider):
        def generate(self, request):
            calls.append(request)
            if stage == "failed":
                raise TimeoutError
            if stage == "in_flight":
                restrict()
            return LLMResult(status="succeeded", provider_model=self.name, text="Внутренняя задача")

    replies = ReplyService(LLMService(path, PrivateReply()))
    if stage == "failed":
        cid = ConversationService(path).send(1, 1, "Статус?", "b"*32, provider="fake")
    else:
        meeting = MeetingService(path)
        cid = meeting.create(1, [1, 2], dict(title="План", agenda="Объём", minutes=30,
                                             day="2032-05-03", start="09:00", expected_version=5))
        meeting.send(cid, dict(body="Статус?", command_id="b"*32), provider="fake", recipient=1)
    if stage == "saved":
        with connect(path) as db:
            db.execute("CREATE TRIGGER stop_delivery BEFORE INSERT ON messages BEGIN SELECT RAISE(ABORT,'stop'); END")
        with pytest.raises(sqlite3.IntegrityError):
            replies.run(cid)
        with connect(path) as db:
            db.execute("DROP TRIGGER stop_delivery")
    else:
        replies.run(cid)
    assert "Внутренняя задача" in calls[0].model_dump_json()
    if stage != "in_flight":
        status = replies.status(cid)
        restrict()
        with pytest.raises(StaleVersion):
            replies.retry(cid, dict(request_id=status["request_id"], attempt="1"), meeting=stage == "saved")
    assert len(calls) == 1
    assert replies.status(cid) is None
    with connect(path) as db:
        assert not db.execute("SELECT 1 FROM messages WHERE speaker<>0").fetchone()
