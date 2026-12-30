import sqlite3

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db.connection import connect
from app.db.migrate import migrate
from app.main import create_app
from app.modules.management.budget import BudgetService, Conflict
from app.modules.projects.schemas import ProjectCreate
from app.modules.projects.service import ProjectService
from app.modules.simulation.service import SimulationService

EXPENSE = dict(source="INV-1", category="services", amount="10,01", details="Хостинг")
PLAN = dict(expected_version=1, approved="9.99", planned="10", forecast="12,30")


@pytest.fixture
def budget(tmp_path):
    path = Settings(tmp_path).database_path
    migrate(path)
    for key in ("ONE", "TWO"):
        ProjectService(path).create(ProjectCreate(key=key, name=key, methodology="Kanban"))
    return BudgetService(path)


def test_budget_ledger_and_history(budget):
    page = budget.report(1)
    day = page["virtual_date"]
    assert page["actual"] == 0 and page["plan"] is None and not page["resources"]
    budget.revise(1, PLAN)
    with pytest.raises(Conflict):
        budget.revise(1, PLAN)
    budget.record_expense(1, EXPENSE)
    budget.record_expense(1, EXPENSE)
    with pytest.raises(Conflict):
        budget.record_expense(1, EXPENSE | {"amount": "11"})
    assert budget.report(2)["actual"] == 0
    budget.record_expense(2, EXPENSE)
    SimulationService(budget.path).advance(1, day, "close")
    budget.revise(1, PLAN | dict(expected_version=2, planned="14", forecast=""))
    budget.record_expense(1, EXPENSE | dict(source="INV-2"))
    migrate(budget.path)
    prior = BudgetService(budget.path).report(1, day)
    assert (prior["actual"], prior["remaining"], prior["variance"]) == (1001, -2, -1)
    assert prior["plan"]["forecast"] == 1230 and len(prior["ledger"]) == 1
    latest = budget.report(1)
    assert latest["actual"] == 2002 and latest["plan"]["forecast"] is None
    assert latest["variance"] == -602 and len(latest["timeline"]) == 2


def test_expense_validation_and_rollback(budget):
    for amount in ("0", "1.005", "-1", 1.1, True, "1e2", "92233720368547758.08"):
        with pytest.raises(ValidationError):
            budget.record_expense(1, EXPENSE | dict(amount=amount))
    for field in ({"source": " "}, {"category": "work"}, {"day": "2032-01-01"}):
        with pytest.raises(ValidationError):
            budget.record_expense(1, EXPENSE | field)
    with connect(budget.path) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON expenses
                      BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        before = db.execute("SELECT COUNT(*) FROM domain_events").fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        budget.record_expense(1, EXPENSE)
    with connect(budget.path) as db:
        assert db.execute("SELECT COUNT(*) FROM domain_events").fetchone() == before
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_budget_page(budget):
    app = create_app(Settings(budget.path.parent))
    url = "/projects/1/budget"
    csrf = {"csrf": app.state.csrf, "expected_day": budget.report(1)["virtual_date"]}
    hx = {"HX-Request": "true"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
        assert "бюджет ещё не задан" in (await c.get(url)).text
        assert (await c.get("/projects/999/budget")).status_code == 404
        assert (await c.get(url + "?day=9999-12-31")).status_code == 422
        assert (await c.get(url + "?day=bad")).status_code == 422
        assert (await c.post(url + "/expense", data=EXPENSE)).status_code == 403
        assert (await c.post(url + "/plan", data=PLAN | csrf)).status_code == 303
        assert (await c.post(url + "/plan", data=PLAN | csrf, headers=hx)).status_code == 409
        invalid = await c.post(url + "/plan", data=PLAN | csrf | {"planned": "bad"}, headers=hx)
        assert invalid.status_code == 422 and 'name="expected_version" value="1"' in invalid.text
        response = await c.post(url + "/expense", data=EXPENSE | csrf | {"details": "<test>"}, headers=hx)
        assert response.status_code == 200 and "−0,02 ₽" in response.text and "&lt;test&gt;" in response.text
        assert (await c.post(url + "/expense", data=EXPENSE | csrf)).status_code == 409
        assert "INV-1" not in (await c.get("/projects/2/budget")).text
        SimulationService(budget.path).advance(1, csrf["expected_day"], "advance")
        stale = await c.post(url + "/expense", data=EXPENSE | csrf | {"source": "INV-2"}, headers=hx)
        assert stale.status_code == 409 and budget.report(1)["actual"] == 1001
        stale_plan = await c.post(url + "/plan", data=PLAN | csrf | {"expected_version": 2})
        assert stale_plan.status_code == 409 and len(budget.report(1)["revisions"]) == 1
        prior = await c.get(url + "?day=2000-01-01")
        assert "INV-1" not in prior.text and "Записать расход" not in prior.text


def test_budget_upgrade_restore(tmp_path):
    from app.db.migrate import MIGRATIONS

    scripts = tmp_path / "previous"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:27]:
        (scripts / script.name).write_bytes(script.read_bytes())
    db = tmp_path / "old.db"
    migrate(db, scripts)
    ProjectService(db).create(ProjectCreate(key="OLD", name="Проект", methodology="Scrum"))
    previous = set(tmp_path.glob("*.bak"))
    script = MIGRATIONS / "028_budget.sql"
    (scripts / script.name).write_bytes(script.read_bytes())
    migrate(db, scripts)
    backup, = set(tmp_path.glob("*.bak")) - previous
    BudgetService(db).record_expense(1, EXPENSE)
    with connect(db) as source:
        assert source.execute("SELECT amount FROM expenses").fetchone() == (1001,)
    migrate(db)
    assert BudgetService(db).report(1)["actual"] == 1001
    with connect(backup) as source, connect(tmp_path / "restored.db") as restored:
        source.backup(restored)
        assert restored.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (27,)
        assert restored.execute("SELECT key FROM projects").fetchone() == ("OLD",)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)


@pytest.mark.anyio
async def test_budget_conflict_confirmation(budget):
    app = create_app(Settings(budget.path.parent))
    draft = PLAN | dict(csrf=app.state.csrf, expected_day=budget.report(1)["day"], approved="77,23")
    budget.revise(1, PLAN)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
        url = "/projects/1/budget/plan"
        for headers in ({}, {"HX-Request": "true"}):
            conflict = await c.post(url, data=draft, headers=headers)
            assert conflict.status_code == 409 and 'value="77,23"' in conflict.text
            assert 'name="confirm_version" value="2" required' in conflict.text
        budget.revise(1, PLAN | dict(expected_version=2, approved="55"))
        stale = await c.post(url, data=draft | dict(confirm_version=2))
        assert stale.status_code == 409 and 'name="confirm_version" value="3"' in stale.text
        assert budget.report(1)["plan"]["approved"] == 5500
        assert (await c.post(url, data=draft | dict(confirm_version=3))).status_code == 303
        assert budget.report(1)["plan"]["approved"] == 7723
