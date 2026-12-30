import sqlite3

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db.connection import connect
from app.db.migrate import migrate
from app.db.uow import unit_of_work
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
    assert create_app(Settings(path.parent, "dummy")).state.llm is None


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
