import sqlite3

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db.connection import connect
from app.db.migrate import MIGRATIONS, migrate
from app.main import create_app
from app.modules.management.changes import ChangeService, InvalidChange
from app.modules.planning.service import PlanningService
from app.modules.projects.schemas import IssueCreate, ProjectCreate
from app.modules.projects.service import IssueService, ProjectService, StaleVersion

PERSON = dict(name="Заказчик А", role="Спонсор", influence=5, interest=3,
              approval="yes", channel="Встреча", cadence="Каждый вторник")
CR = dict(title="Добавить экспорт", requester=1, approver=1, reason="Для сверки",
          scope="Отчёт в CSV", impact="Два дня, без закупок", requirement="")
DECISION = dict(request_id=1, outcome="approved", rationale="Есть резерв")


@pytest.fixture
def service(tmp_path):
    path = Settings(tmp_path).database_path
    migrate(path)
    for key in ("ONE", "TWO"):
        ProjectService(path).create(ProjectCreate(key=key, name=key, methodology="Hybrid"))
    return ChangeService(path)


def send(service, action, data, pid=1, **overrides):
    page = service.page(pid)
    command = dict(data, expected_version=page["project"]["version"], expected_day=page["virtual_date"])
    service.apply(pid, action, command | overrides)


def test_scope_and_baselines(service):
    planning = PlanningService(service.path)
    IssueService(service.path).create(1, IssueCreate(title="План", type="Task", priority="Low"))
    planning.change_schedule(1, "duration", dict(expected_version=1, issue_id=1, days=1))
    planning.capture_baseline(1, dict(expected_version=2))
    send(service, "register", PERSON)
    send(service, "submit", CR)
    send(service, "contact", dict(request_id=1, stakeholder=1, summary="Обсудили срок"))
    send(service, "decide", DECISION)
    with pytest.raises(InvalidChange):
        send(service, "decide", DECISION)
    planning.change_schedule(1, "duration", dict(expected_version=7, issue_id=2, days=2))
    planning.capture_baseline(1, dict(expected_version=8))
    migrate(service.path)
    row, = ChangeService(service.path).page(1)["requests"]
    assert row["baseline"] == row["decision_baseline"] == 1
    assert row["number"] == 2 and row["plans"] == [2]
    assert row["contacts"][0]["summary"] == "Обсудили срок"
    assert row["outcome"] == "approved"


def test_validation_and_rejection(service):
    for bad in (dict(influence=6), dict(interest=True), dict(channel=" "), dict(approval="maybe")):
        with pytest.raises(ValidationError):
            send(service, "register", PERSON | bad)
    send(service, "register", PERSON, 2)
    send(service, "register", PERSON, approval="no")
    for bad in ({}, dict(approver=2), dict(requester=99)):
        with pytest.raises(InvalidChange):
            send(service, "submit", CR | bad)
    send(service, "register", PERSON, name="Куратор")
    with pytest.raises(InvalidChange):
        send(service, "submit", CR, requester=2, approver=3, requirement="1")
    send(service, "submit", CR, requester=2, approver=3)
    with pytest.raises(InvalidChange):
        send(service, "contact", dict(request_id=1, stakeholder=1, summary="Чужой участник"))
    with pytest.raises(StaleVersion):
        send(service, "decide", DECISION, expected_version=1)
    with pytest.raises(StaleVersion):
        send(service, "decide", DECISION, expected_day="2000-01-01")
    with pytest.raises(InvalidChange):
        send(service, "decide", DECISION, 2)
    with pytest.raises(ValidationError):
        send(service, "decide", DECISION, rationale=" ")
    send(service, "decide", DECISION, outcome="rejected")
    assert service.page(1)["requests"][0]["outcome"] == "rejected"
    assert not service.page(2)["requests"]
    with connect(service.path) as db:
        assert not db.execute("SELECT id FROM issues").fetchall()


def test_atomic_approval(service):
    send(service, "register", PERSON)
    send(service, "submit", CR)
    with connect(service.path) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON change_decisions
                      BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        before = db.execute("SELECT COUNT(*) FROM domain_events").fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        send(service, "decide", DECISION)
    with connect(service.path) as db:
        assert db.execute("SELECT COUNT(*) FROM domain_events").fetchone() == before
        assert not db.execute("SELECT id FROM issues").fetchall()
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    assert service.page(1)["project"]["version"] == 3


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_changes_ui(service):
    from app.modules.projects.service import RequirementService

    requirements = RequirementService(service.path)
    requirements.apply(1, "add", dict(expected_version=1, kind="ФТ", statement="Экспорт", criteria="CSV"))
    requirements.apply(1, "approve", dict(expected_version=2, number=1))
    app = create_app(Settings(service.path.parent))
    base = "/projects/1/changes"
    day = service.page(1)["virtual_date"]
    params = dict(csrf=app.state.csrf, expected_day=day, expected_version=3)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
        assert "Добавить в реестр" in (await c.get(base)).text
        assert (await c.post(base+"/register", data=PERSON)).status_code == 403
        assert (await c.post(base+"/register", data=params | PERSON)).status_code == 303
        assert (await c.post(base+"/register", data=params | PERSON)).status_code == 409
        params["expected_version"] = 4
        headers = {"HX-Request": "true"}
        response = await c.post(base+"/submit", data=params | CR | dict(scope=" ", title="<script>"),
                                headers=headers)
        assert response.status_code == 422 and "&lt;script&gt;" in response.text
        response = await c.post(base+"/submit", data=params | CR | dict(requirement="1"), headers=headers)
        assert response.status_code == 200 and "REQ-1 · v1" in response.text and "<html" not in response.text
        params["expected_version"] = 5
        assert (await c.post(base+"/decide", data=params | DECISION | dict(approver=2))).status_code == 422
        result = await c.post(base+"/decide", data=params | DECISION, headers=headers)
        assert result.status_code == 200 and '/projects/1/issues/1' in result.text
        assert "CR-1" in (await c.get("/projects/1/issues/1")).text
        assert "CR-1" not in (await c.get("/projects/2/changes")).text


def test_upgrade_and_restore(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    path = tmp_path / "upgrade.db"
    for script in sorted(MIGRATIONS.glob("*.sql"))[:29]:
        (scripts / script.name).write_bytes(script.read_bytes())
    migrate(path, scripts)
    ProjectService(path).create(ProjectCreate(key="OLD", name="Проект", methodology="Waterfall"))
    previous = set(tmp_path.glob("*.bak"))
    script = MIGRATIONS / "030_changes.sql"
    (scripts / script.name).write_bytes(script.read_bytes())
    migrate(path, scripts)
    backup, = set(tmp_path.glob("*.bak")) - previous
    with connect(backup) as source, connect(tmp_path / "restore.db") as restored:
        source.backup(restored)
        assert restored.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (29,)
        assert restored.execute("SELECT key FROM projects").fetchone() == ("OLD",)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert ChangeService(path).page(1)["project"]["key"] == "OLD"
    with connect(path) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
