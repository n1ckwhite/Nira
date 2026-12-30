import sqlite3

import httpx
import pytest

from app.config import Settings
from app.db.connection import connect
from app.db.migrate import MIGRATIONS, migrate
from app.main import create_app
from app.modules.management.budget import BudgetService, Conflict
from app.modules.metrics.evm import calculate
from app.modules.planning.service import PlanningService
from app.modules.projects.repository import initialize_workspace
from app.modules.projects.schemas import IssueCreate, IssueMove, ProjectCreate
from app.modules.projects.service import IssueService, ProjectService
from app.modules.simulation.service import SimulationService

DAY = "2032-05-03"
VALUES = dict(revision="1", value_1="100,01", value_2="50")


def test_evm_ratios_and_rounding():
    assert calculate(300, 150, 100, 125) == dict(
        bac=300, pv=150, ev=100, ac=125, cv=-25, sv=-50, cpi=0.8, spi=2/3, eac=375)
    for ac, ev in [(0, 0), (0, 1), (10, 0)]:
        result = calculate(100, 0, ev, ac)
        assert result["eac"] is None and result["spi"] is None
        assert result["cpi"] == (0 if ac else None)
    assert calculate(3, 0, 2, 1)["eac"] == 2


@pytest.fixture
def budget(tmp_path):
    path = Settings(tmp_path).database_path
    migrate(path)
    with connect(path) as db:
        initialize_workspace(db, DAY)
    for key in ("ONE", "TWO"):
        ProjectService(path).create(ProjectCreate(key=key, name=key, methodology="Kanban"))
    planning = PlanningService(path)
    for i in (1, 2):
        IssueService(path).create(1, IssueCreate(title=f"Задача {i}", type="Task", priority="Low"))
        planning.change_schedule(1, "duration", dict(expected_version=i, issue_id=i, days=i))
    planning.capture_baseline(1, dict(expected_version=3))
    return BudgetService(path)


def test_as_of_and_reopen(budget):
    assert budget.report(1)["evm"] is None
    budget.value_baseline(1, VALUES, expected_day=DAY)
    assert budget.report(2)["evm"] is None
    assert budget.report(1)["evm"]["metrics"] == calculate(15001, 10001, 0, 0)
    issues = IssueService(budget.path)
    for v, target in enumerate(("todo", "in_progress", "code_review", "qa", "done"), 1):
        issues.move(1, 2, IssueMove(expected_version=v, target=target))
    budget.record_expense(1, dict(source="A", category="other", amount="80", details="Аренда"))
    SimulationService(budget.path).advance(1, DAY, "close")
    issues.move(1, 2, IssueMove(expected_version=6, target="in_progress"))
    assert budget.report(1)["evm"]["metrics"] == calculate(15001, 15001, 0, 8000)
    PlanningService(budget.path).capture_baseline(1, dict(expected_version=4))
    assert budget.report(1)["evm"]["revision"] == 1
    with pytest.raises(Conflict):
        budget.value_baseline(1, VALUES, expected_day="2032-05-04")
    budget.value_baseline(1, VALUES | dict(revision="2", value_1="0"), expected_day="2032-05-04")
    assert budget.report(1)["evm"]["metrics"]["bac"] == 5000
    migrate(budget.path)
    prior = BudgetService(budget.path).report(1, DAY)["evm"]
    assert prior["revision"] == 1 and prior["metrics"] == calculate(15001, 10001, 5000, 8000)


def test_rollback(budget):
    with connect(budget.path) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON evm_values WHEN NEW.issue_id=2
                      BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        before = db.execute("SELECT COUNT(*) FROM domain_events").fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        budget.value_baseline(1, VALUES, expected_day=DAY)
    with connect(budget.path) as db:
        assert db.execute("SELECT COUNT(*) FROM domain_events").fetchone() == before
        assert not db.execute("SELECT * FROM evm_values").fetchall()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_evm_ui(budget):
    app = create_app(Settings(budget.path.parent))
    url = "/projects/1/budget/evm"
    data = VALUES | dict(csrf=app.state.csrf, expected_day=DAY)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
        assert 'name="value_1"' in (await c.get("/projects/1/budget")).text
        assert (await c.post(url, data=VALUES)).status_code == 403
        assert (await c.post("/projects/2/budget/evm", data=data)).status_code == 409
        for extra in (dict(value_1="-1"), dict(value_2="1.001"), dict(value_3="10"),
                      dict(value_1="0", value_2="0"), dict(value_2="92233720368547758.08")):
            assert (await c.post(url, data=data | extra)).status_code == 422
        assert (await c.post(url, data=data | dict(expected_day="2032-05-02"))).status_code == 409
        result = await c.post(url, data=data, headers={"HX-Request": "true"})
        assert result.status_code == 200 and "150,01 ₽" in result.text
        assert (await c.post(url, data=data)).status_code == 409
        assert "150,01 ₽" in (await c.get("/projects/1/reports")).text
        assert "150,01 ₽" not in (await c.get("/projects/1/reports?end=2032-05-02")).text
        assert "150,01 ₽" not in (await c.get("/projects/2/reports")).text


def test_evm_upgrade(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    path = tmp_path / "old.db"
    for script in sorted(MIGRATIONS.glob("*.sql"))[:28]:
        (scripts / script.name).write_bytes(script.read_bytes())
    migrate(path, scripts)
    ProjectService(path).create(ProjectCreate(key="OLD", name="Проект", methodology="Kanban"))
    previous = set(tmp_path.glob("*.bak"))
    script = MIGRATIONS / "029_evm.sql"
    (scripts / script.name).write_bytes(script.read_bytes())
    migrate(path, scripts)
    backup, = set(tmp_path.glob("*.bak")) - previous
    with connect(backup) as source, connect(tmp_path / "restored.db") as restored:
        source.backup(restored)
        assert restored.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (28,)
        assert restored.execute("SELECT key FROM projects").fetchone() == ("OLD",)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    with connect(path) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
