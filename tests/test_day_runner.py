import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.db.connection import connect
from app.db.migrate import MIGRATIONS, migrate
from app.modules.company.service import CompanyService
from app.modules.projects.schemas import ProjectCreate
from app.modules.projects.service import NotFound, ProjectService, StaleVersion
from app.modules.simulation.service import ScenarioService, SimulationService

DAY = "2032-05-03"


def seed(path):
    scenarios = ScenarioService(path)
    scenarios.instantiate({"preview": scenarios.preview()["preview"]})


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "workspace.db"
    migrate(path)
    seed(path)
    return path


def test_day_shared_capacity_calendar_and_history(path):
    pid = ProjectService(path).create(ProjectCreate(key="PM", name="План", methodology="Scrum")).id
    company = CompanyService(path)
    company.apply(pid, "join", dict(expected_version=5, employee_id=1))
    company.schedule(pid, DAY, 1, "meeting", dict(expected_version=6, minutes=60, start="09:00"))
    company.schedule(1, DAY, 1, "allocation", dict(expected_version=7, minutes=300))
    company.schedule(pid, "2032-05-04", None, "workday", dict(expected_version=8, minutes=0))
    with connect(path) as db:
        db.execute("UPDATE issues SET sp=5,planned_minutes=90 WHERE id=1")
    result = SimulationService(path).advance(1, DAY, "first")
    assert (result.from_day, result.to_day, result.state_version) == (DAY, "2032-05-05", 2)
    with connect(path) as db:
        db.execute("UPDATE issues SET sp=8 WHERE id=1")
        snapshot = json.loads(db.execute("SELECT payload FROM simulation_daily_snapshots").fetchone()[0])
        assert db.execute("SELECT virtual_date,day_index,state_version FROM workspaces").fetchone() == (
            "2032-05-05", 1, 2)
        assert db.execute("SELECT virtual_date,event_type FROM domain_events WHERE id=?",
                          (result.event_id,)).fetchone() == (DAY, "simulation.day_closed")
    assert [p["id"] for p in snapshot["projects"]] == [1, pid]
    project = snapshot["projects"][0]
    assert project["buckets"]["pending"] == 3 and project["workflow_version"] == 1
    assert (project["issues"][0]["sp"], project["issues"][0]["planned_minutes"]) == (5, 90)
    assert project["issues"][1]["sp"] is None
    assert [p["employee_id"] for p in snapshot["capacity"]] == [1, 2, 3]
    person = snapshot["capacity"][0]
    assert (person["meeting"], person["available"], person["free"]) == (60, 420, 120)
    restarted = SimulationService(path)
    restarted.advance(1, result.to_day, "second")
    assert restarted.advance(1, DAY, "first") == result
    with pytest.raises(StaleVersion):
        restarted.advance(1, DAY, "third")
    with pytest.raises(StaleVersion):
        restarted.advance(1, "2032-05-06", "first")


def test_day_concurrent_retry_and_rollback(path):
    service = SimulationService(path)
    with connect(path) as db:
        db.execute("""CREATE TRIGGER fail_day BEFORE UPDATE OF virtual_date ON workspaces
                      BEGIN SELECT RAISE(ABORT, 'day failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="day failed"):
            service.advance(1, DAY, "retry")
        for table in ("simulation_day_runs", "simulation_daily_snapshots"):
            assert not db.execute(f"SELECT * FROM {table}").fetchall()
        assert not db.execute("SELECT id FROM domain_events WHERE event_type='simulation.day_closed'").fetchall()
        assert db.execute("SELECT virtual_date,day_index,state_version FROM workspaces").fetchone() == (DAY, 0, 1)
        db.execute("DROP TRIGGER fail_day")
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: service.advance(1, DAY, "retry"), range(2))
    assert a == b
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM simulation_day_runs").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM simulation_daily_snapshots").fetchone() == (1,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_day_validation_and_weekends(path):
    advance = SimulationService(path).advance
    with pytest.raises(NotFound):
        advance(2, DAY, "other")
    for day, key in [(DAY, ""), (DAY, " x"), ("2032-02-31", "test"), ("20320503", "test")]:
        with pytest.raises(ValueError):
            advance(1, day, key)
    with connect(path) as db:
        db.execute("UPDATE workspaces SET virtual_date='2032-05-07'")
        db.execute("INSERT INTO calendar_days VALUES (1,'2032-05-08',120)")
    assert advance(1, "2032-05-07", "fri").to_day == "2032-05-08"
    assert advance(1, "2032-05-08", "sat").to_day == "2032-05-10"
    with connect(path) as db:
        db.execute("UPDATE workspaces SET virtual_date='9999-12-31'")
    with pytest.raises(ValueError):
        advance(1, "9999-12-31", "end")


def test_day_upgrade_and_restore(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:19]:
        (scripts / script.name).write_bytes(script.read_bytes())
    path = tmp_path / "workspace.db"
    migrate(path, scripts)
    seed(path)
    before = set(tmp_path.glob("*.bak"))
    migrate(path)
    backup, = set(tmp_path.glob("*.bak")) - before
    with connect(backup) as source, connect(tmp_path / "restore.db") as restored:
        source.backup(restored)
        assert restored.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (19,)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not restored.execute("PRAGMA foreign_key_check").fetchall()
        assert restored.execute("SELECT seed FROM scenario_instances").fetchone() == (26001,)
    assert SimulationService(path).advance(1, DAY, "upgrade").to_day == "2032-05-04"


def test_day_competing_commands_without_company(tmp_path):
    path = tmp_path / "manual.db"
    migrate(path)
    service = SimulationService(path)
    with pytest.raises(NotFound):
        service.advance(1, DAY, "empty")
    ProjectService(path).create(ProjectCreate(key="PM", name="План", methodology="Kanban"))
    with connect(path) as db:
        db.execute("UPDATE workspaces SET virtual_date='2032-05-07'")

    def attempt(key):
        try:
            return service.advance(1, "2032-05-07", key)
        except StaleVersion:
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, ["tab-1", "tab-2"]))
    winner, = [item for item in results if item]
    assert winner.to_day == "2032-05-10"
    with connect(path) as db:
        assert db.execute("SELECT command_id FROM simulation_day_runs").fetchall() == [(winner.command_id,)]
        assert db.execute("SELECT COUNT(*) FROM domain_events WHERE event_type='simulation.day_closed'").fetchone() == (1,)
        snapshot = json.loads(db.execute("SELECT payload FROM simulation_daily_snapshots").fetchone()[0])
        assert snapshot["capacity"] == [] and snapshot["projects"][0]["issues"] == []


def test_day_overtime_opens_nonworking_date_without_changing_regular_hours(path):
    company = CompanyService(path)
    with connect(path) as db:
        db.execute("UPDATE workspaces SET virtual_date='2032-05-07'")
    saturday = "2032-05-08"
    company.schedule(1, saturday, 1, "overtime", dict(expected_version=5, minutes=120))
    company.schedule(1, saturday, 1, "allocation", dict(expected_version=6, minutes=90))
    company.schedule(1, "2032-05-09", 2, "overtime", dict(expected_version=7, minutes=30))
    company.schedule(1, "2032-05-09", 2, "overtime", dict(expected_version=8, minutes=0))
    advance = SimulationService(path).advance
    friday = advance(1, "2032-05-07", "fri")
    assert friday.to_day == saturday and friday.rules_version == 2
    result = advance(1, saturday, "sat")
    assert result.to_day == "2032-05-10"
    with connect(path) as db:
        snapshot = json.loads(db.execute("SELECT payload FROM simulation_daily_snapshots WHERE run_id=?",
                                         (result.run_id,)).fetchone()[0])
    assert snapshot["workday"] == 0
    first, second, _ = snapshot["capacity"]
    assert (first["overtime"], first["available"], first["free"]) == (120, 120, 30)
    assert second["available"] == 0


def test_day_overtime_on_company_holiday(path):
    company = CompanyService(path)
    holiday = "2032-05-04"
    company.schedule(1, holiday, None, "workday", dict(expected_version=5, minutes=0))
    company.schedule(1, holiday, 2, "overtime", dict(expected_version=6, minutes=60))
    assert SimulationService(path).advance(1, DAY, "mon").to_day == holiday
