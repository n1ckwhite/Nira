import json
import re
import sqlite3

import httpx
import pytest

from app.config import Settings
from app.db.connection import connect
from app.db.migrate import migrate
from app.integrations.llm.provider import FakeProvider, LLMResult, sample
from app.integrations.llm.service import LLMService
from app.main import create_app
from app.modules.communication.meetings import MeetingService
from app.modules.communication.proposals import ProposalService
from app.modules.projects.service import StaleVersion
from app.modules.simulation.service import ScenarioService


@pytest.fixture
def settings(tmp_path):
    settings = Settings(tmp_path)
    migrate(settings.database_path)
    return settings


@pytest.fixture
def closed(settings):
    scenarios = ScenarioService(settings.database_path)
    scenarios.instantiate({"preview": scenarios.preview()["preview"]})
    meetings = MeetingService(settings.database_path)
    mid = meetings.create(1, [1], dict(title="План", agenda="Объём", minutes=30,
                                       day="2032-05-03", start="09:00", expected_version=5))
    meetings.update(mid, "close", dict(expected_version=1, minutes_text="Проверить срок", decisions=""))
    return mid


RID = "a"*32


def test_scenario_atomic_restart(settings):
    path = settings.database_path
    service = ProposalService(LLMService(path))
    service.generate(RID, "Портал")
    service.generate(RID, "Портал")
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM projects").fetchone() == (0,)
        assert db.execute("SELECT COUNT(*) FROM llm_requests").fetchone() == (1,)
        db.execute("""CREATE TRIGGER stop BEFORE UPDATE ON llm_proposals
                      BEGIN SELECT RAISE(ABORT,'rollback'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        service.decide(RID, "approve")
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM employees").fetchone() == (0,)
        db.execute("DROP TRIGGER stop")
    restarted = ProposalService(LLMService(path))
    assert restarted.preview(RID)["scenario"].project.name == "Портал"
    for _ in range(2):
        restarted.decide(RID, "approve")
    with pytest.raises(StaleVersion):
        restarted.decide(RID, "reject")
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM scenario_instances").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM domain_events WHERE event_type='proposal.approved'").fetchone() == (1,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_stale_minutes_and_reject(settings, closed):
    service = ProposalService(LLMService(settings.database_path))
    service.generate(RID, "", closed)
    meetings = MeetingService(settings.database_path)
    meetings.update(closed, "edit", dict(expected_version=2, minutes_text="Новый план", decisions=""))
    with pytest.raises(StaleVersion):
        service.decide(RID, "approve")
    service.decide(RID, "reject")
    assert not meetings.page(closed)["items"]
    assert service.preview(RID)["proposal"]["status"] == "rejected"


@pytest.mark.parametrize("body", ['{"type":"exec","sql":"DROP TABLE projects"}',
                                  '{"type":"suggest_action_item","owner":1,"owner":0,"due":"2032-05-03","summary":"X"}', '{"type":"suggest_action_item","owner":2,'
                                  '"summary":"Задача","due":"2032-05-03"}'])
def test_invalid_action(settings, closed, body):
    class Invalid(FakeProvider):
        def generate(self, request):
            return LLMResult(status="succeeded", provider_model="fake", text=body)

    with pytest.raises(ValueError):
        ProposalService(LLMService(settings.database_path, Invalid())).generate(RID, "", closed)
    assert not MeetingService(settings.database_path).page(closed)["items"]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_proposal_routes(settings, closed):
    app = create_app(settings)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client:
        for mid in (None, closed):
            url = "/proposals" + (f"?meeting={mid}" if mid else "")
            page = await client.get(url)
            data = {k: re.search(f'name="{k}" value="([^"]+)"', page.text)[1] for k in ("csrf", "request_id")}
            if not mid:
                data["brief"] = "<script>пример</script>"
            assert (await client.post(url, data=data | {"csrf": "bad"})).status_code == 403
            assert (await client.post(url, data=data | {"request_id": " " + data["request_id"]})).status_code == 422
            response = await client.post(url, data=data, follow_redirects=True)
            assert response.status_code == 200 and "Подтвердить" in response.text
            assert "<script>пример" not in response.text
            decision = "/proposals/" + data["request_id"] + "/approve"
            assert (await client.post(decision, data={"owner": 0, "csrf": data["csrf"]})).status_code == 422
            assert (await client.post(decision, data={"csrf": data["csrf"]})).status_code == 303
    assert [i["status"] for i in MeetingService(settings.database_path).page(closed)["items"]] == ["confirmed"]


def test_openrouter_preview_outside_transaction(settings):
    from app.integrations.llm.openrouter import OpenRouterProvider

    path = settings.database_path
    calls = []

    def respond(request):
        with connect(path) as db:
            db.execute("PRAGMA busy_timeout=1")
            db.execute("BEGIN IMMEDIATE")
            assert db.execute("SELECT status FROM llm_requests").fetchone() == ("pending",)
        system, user = json.loads(request.content)["messages"]
        assert "Недоверенное описание" not in system["content"]
        assert "proposal_state" not in json.loads(user["content"])
        assert json.loads(user["content"])["summary"] == "Недоверенное описание"
        calls.append(True)
        message = dict(role="assistant", content=json.dumps(sample("scenario_v1")))
        return httpx.Response(200, json=dict(model="demo", choices=[dict(message=message, finish_reason="stop")]))

    provider = OpenRouterProvider("dummy", transport=httpx.MockTransport(respond))
    service = ProposalService(LLMService(path, provider))
    service.generate(RID, "Недоверенное описание")
    assert calls == [True]
    assert service.preview(RID)["scenario"].project.key == "PORTAL"
    service.decide(RID, "reject")
    with connect(path) as db:
        assert db.execute("SELECT virtual_date FROM workspaces").fetchone() == (None,)
        assert db.execute("SELECT status,decided_at IS NOT NULL FROM llm_proposals").fetchone() == ("rejected", 1)
        assert not db.execute("SELECT 1 FROM projects").fetchone()


@pytest.mark.parametrize("change", [
    {"team": sample("scenario_v1")["team"][:2]},
    {"team": sample("scenario_v1")["team"][1:]},
    {"backlog": [dict(type="Epic", priority="High", title="Только эпик")]},
    {"schema_version": 2}, {"exec": "eval()"}, {"start_day": "9999-12-31"},
    {"rules": [dict(id="blocked", type="scenario", phase="after_work", message="Срок",
                    effect="blocker", issue=20, resolution="unblock")]},
])
def test_bad_generated_scenario_has_no_preview(settings, change):
    from app.modules.projects.service import NotFound

    class Invalid(FakeProvider):
        def generate(self, request):
            body = json.dumps(sample("scenario_v1") | change)
            return LLMResult(status="succeeded", provider_model=self.name, text=body)

    service = ProposalService(LLMService(settings.database_path, Invalid()))
    with pytest.raises(ValueError):
        service.generate(RID, "Портал")
    with pytest.raises(NotFound):
        service.preview(RID)


def test_changed_day_invalidates_scenario(settings, closed):
    from app.modules.simulation.service import SimulationService

    service = ProposalService(LLMService(settings.database_path))
    service.generate(RID, "Портал")
    SimulationService(settings.database_path).advance(1, "2032-05-03", "next")
    assert service.preview(RID)["stale"]
    with pytest.raises(StaleVersion):
        service.decide(RID, "approve")
    with connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM projects").fetchone() == (1,)


def test_replay_cannot_rebind_saved_result_to_new_minutes(settings, closed):
    path = settings.database_path
    meetings = MeetingService(path)
    prefix = "А" * 2000
    meetings.update(closed, "edit", dict(expected_version=2, minutes_text=prefix + "1", decisions=""))
    calls = []

    class EditDuringGeneration(FakeProvider):
        def generate(self, request):
            calls.append(request.request_id)
            # Only the version changes in the request context. The excerpt is identical.
            meetings.update(closed, "edit", dict(expected_version=3, minutes_text=prefix + "2", decisions=""))
            return super().generate(request)

    for _ in range(2):
        service = ProposalService(LLMService(path, EditDuringGeneration()))
        with pytest.raises(StaleVersion):
            service.generate(RID, "", closed)
    assert calls == [RID]
    assert not service.history(closed)["history"]


@pytest.mark.anyio
async def test_open_meeting_proposal_form(settings):
    scenarios = ScenarioService(settings.database_path)
    scenarios.instantiate({"preview": scenarios.preview()["preview"]})
    mid = MeetingService(settings.database_path).create(
        1, [1], dict(title="План", agenda="Объём", minutes=30,
                     day="2032-05-03", start="09:00", expected_version=5))
    app = create_app(settings)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client:
        url = f"/proposals?meeting={mid}"
        response = await client.get(url)
        assert response.status_code == 409
        assert "закрытой встречи" in response.text
        csrf = re.search('name="csrf" value="([^"]+)"', (await client.get("/proposals")).text)[1]
        assert (await client.post(url, data={"csrf": csrf})).status_code == 409
