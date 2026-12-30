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
    versions = []
    for backup in set(tmp_path.glob("*.bak")) - before:
        with connect(backup) as source, connect(tmp_path / "restore.db") as restored:
            source.backup(restored)
            versions.append(restored.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0])
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert not restored.execute("PRAGMA foreign_key_check").fetchall()
            assert restored.execute("SELECT seed FROM scenario_instances").fetchone() == (26001,)
    assert sorted(versions) == [19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29]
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
    assert friday.to_day == saturday and friday.rules_version == 5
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


def plan(path, number=1, pid=1, minutes=450):
    from app.modules.projects.schemas import IssueMove, WorkPlan
    from app.modules.projects.service import IssueService

    service = IssueService(path)
    service.plan_work(pid, number, WorkPlan(expected_version=1, developer=1, reviewer=2, tester=3,
                                           development=minutes, review=95, qa=104, context=100))
    service.move(pid, number, IssueMove(target="todo", expected_version=2))


def test_execution_stages_capacity_retry_rework(path):
    from app.modules.projects.schemas import IssueMove
    from app.modules.projects.service import IssueService

    plan(path)
    CompanyService(path).schedule(1, DAY, 1, "meeting", dict(expected_version=5, minutes=60, start="09:00"))
    day = DAY
    for index, code in enumerate(["in_progress", "code_review", "qa", "done"]):
        result = SimulationService(path).advance(1, day, str(index))
        assert SimulationService(path).advance(1, day, str(index)) == result
        day = result.to_day
        issue = ProjectService(path).detail(1, 1)["issues"][0]
        assert issue["code"] == code
    with connect(path) as db:
        assert db.execute("""SELECT employee_id,minutes,progress,cost_kopecks FROM issue_work_logs
                             ORDER BY day""").fetchall() == [
            (1, 420, 420, 1260000), (1, 30, 30, 90000), (2, 100, 95, 266667), (3, 100, 104, 316667)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    IssueService(path).move(1, 1, IssueMove(target="in_progress", expected_version=issue["version"]))
    SimulationService(path).advance(1, day, "rework")
    with connect(path) as db:
        assert db.execute("SELECT minutes FROM issue_work_logs WHERE day=?", (day,)).fetchone() == (450,)


def test_execution_dependency_blocker_wip_and_rollback(path):
    from app.modules.projects.schemas import IssueMove
    from app.modules.projects.service import IssueService

    plan(path, minutes=30)
    plan(path, 2, minutes=50)
    plan(path, 3, minutes=20)
    service = IssueService(path)
    service.move(1, 3, IssueMove(target="block", reason="Нет доступа", expected_version=3))
    with connect(path) as db:
        db.execute("INSERT INTO issue_dependencies(project_id,successor_id,predecessor_id,lag) VALUES (1,2,1,1)")
        db.execute("UPDATE workflow_states SET wip_limit=1 WHERE code='in_progress'")
        db.execute("""CREATE TRIGGER fail_day BEFORE UPDATE OF virtual_date ON workspaces
                      BEGIN SELECT RAISE(ABORT, 'day failed'); END""")
        advance = SimulationService(path).advance
        with pytest.raises(sqlite3.IntegrityError):
            advance(1, DAY, "retry")
        assert not db.execute("SELECT * FROM issue_work_logs").fetchall()
        assert not db.execute("SELECT * FROM issue_stages WHERE remaining!=effort").fetchall()
        assert db.execute("SELECT version FROM issues WHERE id=1").fetchone() == (3,)
        db.execute("DROP TRIGGER fail_day")
        day = DAY
        for i in range(5):
            day = advance(1, day, str(i)).to_day
        assert db.execute("SELECT issue_id FROM issue_work_logs ORDER BY day").fetchall() == [(1,)]*3 + [(2,)]


def test_execution_shared_employee_reservations_and_dod(path):
    from app.modules.projects.schemas import IssueCreate, IssueMove, ScrumRules
    from app.modules.projects.service import IssueService, ScrumService

    plan(path, minutes=600)
    pid = ProjectService(path).create(ProjectCreate(key="PM", name="План", methodology="Scrum")).id
    company = CompanyService(path)
    for eid in (1, 2, 3):
        company.apply(pid, "join", dict(expected_version=4+eid, employee_id=eid))
    company.schedule(pid, DAY, 1, "allocation", dict(expected_version=8, minutes=100))
    service = IssueService(path)
    service.create(pid, IssueCreate(title="Заказ", type="Task", priority="Low"))
    plan(path, pid=pid, minutes=100)
    ScrumService(path).configure(pid, ScrumRules(expected_version=1, product_goal="Цель", dod="Приёмка"))
    day = DAY
    for i in range(4):
        day = SimulationService(path).advance(1, day, str(i)).to_day
    with connect(path) as db:
        assert db.execute("SELECT issue_id,minutes FROM issue_work_logs WHERE day=? ORDER BY issue_id",
                          (DAY,)).fetchall() == [(1, 380), (4, 100)]
        assert db.execute("SELECT count(*) FROM issue_work_logs WHERE issue_id=4").fetchone() == (3,)
    issue = ProjectService(path).detail(pid, 1)["issues"][0]
    assert issue["code"] == "qa" and issue["work"]["stages"]["qa"]["remaining"] == 0
    service.move(pid, 1, IssueMove(target="done", accepted=2, expected_version=issue["version"]))


def test_execution_full_review_lane_waits_without_extra_charges(path):
    from app.modules.projects.schemas import IssueMove
    from app.modules.projects.service import IssueService

    plan(path, minutes=60)
    plan(path, 2, minutes=60)
    with connect(path) as db:
        db.execute("UPDATE workflow_states SET wip_limit=1 WHERE code='code_review'")
    advance = SimulationService(path).advance
    day = advance(1, DAY, "start").to_day
    project = ProjectService(path)
    issue = project.detail(1, 1)["issues"][0]
    assert issue["code"] == "code_review"
    IssueService(path).move(1, 1, IssueMove(target="block", reason="Ждём", expected_version=issue["version"]))
    day = advance(1, day, "full").to_day
    assert project.detail(1, 2)["issues"][0]["code"] == "in_progress"
    IssueService(path).move(1, 1, IssueMove(target="unblock", expected_version=issue["version"]+1))
    advance(1, day, "released")
    second = project.detail(1, 2)["issues"][0]
    assert second["code"] == "code_review" and len(second["work"]["logs"]) == 1


def test_execution_rejects_self_review_only_in_current_cycle(path):
    from app.modules.projects.schemas import IssueMove, WorkPlan
    from app.modules.projects.service import InvalidMove, IssueService

    plan(path, minutes=60)
    day = SimulationService(path).advance(1, DAY, "develop").to_day
    service = IssueService(path)
    project = ProjectService(path)
    issue = project.detail(1, 1)["issues"][0]
    swapped = WorkPlan(expected_version=issue["version"], developer=2, reviewer=1, tester=3,
                       development=60, review=95, qa=104)
    with pytest.raises(InvalidMove):
        service.plan_work(1, 1, swapped)
    assert project.detail(1, 1)["issues"][0]["work"]["stages"] == issue["work"]["stages"]

    service.move(1, 1, IssueMove(target="in_progress", expected_version=issue["version"]))
    service.plan_work(1, 1, swapped.model_copy(update={"expected_version": issue["version"] + 1}))
    day = SimulationService(path).advance(1, day, "rework").to_day
    SimulationService(path).advance(1, day, "review")
    with connect(path) as db:
        assert db.execute("SELECT stage,employee_id FROM issue_work_logs ORDER BY day").fetchall() == [
            ("in_progress", 1), ("in_progress", 2), ("code_review", 1)]


def test_execution_skips_self_review_in_existing_plan(path):
    plan(path, minutes=60)
    advance = SimulationService(path).advance
    day = advance(1, DAY, "develop").to_day
    with connect(path) as db:
        # A plan saved under v3 after swapping developer and reviewer.
        db.execute("""UPDATE issue_stages SET employee_id=CASE stage WHEN 'in_progress' THEN 2 ELSE 1 END
                      WHERE issue_id=1 AND stage!='qa'""")
    advance(1, day, "review")
    issue = ProjectService(path).detail(1, 1)["issues"][0]
    assert issue["code"] == "code_review"
    assert len(issue["work"]["logs"]) == 1


def test_execution_retries_wip_after_lower_ranked_issue_leaves(path):
    from app.modules.projects.schemas import WorkPlan
    from app.modules.projects.service import IssueService

    plan(path, 2, minutes=60)
    IssueService(path).plan_work(1, 2, WorkPlan(expected_version=3, developer=1, reviewer=2, tester=3,
                                              development=60, review=500, qa=104))
    with connect(path) as db:
        db.execute("UPDATE workflow_states SET wip_limit=1 WHERE code='code_review'")
    advance = SimulationService(path).advance
    day = advance(1, DAY, "start").to_day
    plan(path, 1, minutes=60)
    day = advance(1, day, "full").to_day
    project = ProjectService(path)
    assert project.detail(1, 1)["issues"][0]["code"] == "in_progress"
    result = advance(1, day, "released")
    assert advance(1, day, "released") == result
    assert project.detail(1, 2)["issues"][0]["code"] == "qa"
    first = project.detail(1, 1)["issues"][0]
    assert first["code"] == "code_review"
    assert first["work"]["stages"]["code_review"]["remaining"] == 95
    assert len(first["work"]["logs"]) == 1


def test_meeting_capacity_rollback_cancel_and_day(path):
    from app.modules.communication.meetings import MeetingService
    from app.modules.company.capacity import CapacityError

    service = MeetingService(path)
    company = CompanyService(path)
    sim = SimulationService(path)
    plan = dict(title="План", agenda="Объём", minutes=60, day=DAY, start="09:00", expected_version=5)
    future = service.create(1, [1, 2], plan | dict(day="2032-05-04"))
    with pytest.raises(StaleVersion):
        service.send(future, dict(body="Рано", command_id="1"*32))
    with pytest.raises(StaleVersion):
        service.update(future, "close", dict(expected_version=1, minutes_text="Итог"))
    with pytest.raises(CapacityError):
        company.schedule(1, "2032-05-04", 1, "meeting", dict(start="09:00", minutes=0, expected_version=6))
    assert sim.home()["meeting_count"] == 1
    assert sim.home()["meetings"][0]["meeting_id"] == future
    service.update(future, "cancel", dict(expected_version=1))
    assert sim.home()["meeting_count"] == 0
    assert company.availability(2, "2032-05-04")["meeting"] == 0
    company.schedule(1, DAY, 2, "meeting", dict(start="09:00", minutes=30, expected_version=7))
    with pytest.raises(CapacityError):
        service.create(1, [1, 2], plan | dict(expected_version=8))
    assert company.availability(1, DAY)["meeting"] == 0
    assert company.availability(2, DAY)["meeting"] == 30
    assert len(service.page()["meetings"]) == 1
    mid = service.create(1, [1, 2], plan | dict(start="10:00", expected_version=8))
    service.send(mid, dict(body="План", command_id="2"*32))
    service.receive(mid, 1, "Принято", "3"*32)
    service.receive(mid, 2, "Согласовано", "4"*32)
    service.update(mid, "close", dict(expected_version=4, minutes_text="Итог"))
    service.update(mid, "edit", dict(expected_version=5, minutes_text="Новый итог"))
    assert service.page(mid)["meeting"]["minutes_text"] == "Новый итог"
    sim.advance(1, DAY, "meeting")
    with connect(path) as db:
        snapshot = json.loads(db.execute("SELECT payload FROM simulation_daily_snapshots").fetchone()[0])
        assert [(p["meeting"], p["available"]) for p in snapshot["capacity"]] == [(60, 420), (90, 390), (0, 480)]
        assert db.execute("SELECT COUNT(*) FROM capacity_entries WHERE meeting_id=?", (mid,)).fetchone() == (2,)


def test_meeting_upgrade_keeps_dm_history(tmp_path):
    from app.modules.communication.meetings import MeetingService
    from app.modules.communication.service import ConversationService

    scripts = tmp_path / "previous"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:23]:
        (scripts / script.name).write_bytes(script.read_bytes())
    path = tmp_path / "workspace.db"
    migrate(path, scripts)
    seed(path)
    dm = ConversationService(path)
    dm.receive(1, 1, 1, "Прочитано", "a"*32)
    dm.read(1, 1, 1)
    dm.receive(1, 1, 1, "Новое", "b"*32)
    before = dm.inbox(1, 1)
    backups = set(tmp_path.glob("*.bak"))
    migrate(path)
    versions = set()
    for backup in set(tmp_path.glob("*.bak")) - backups:
        with connect(backup) as source:
            versions.add(source.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0])
        assert ConversationService(backup).inbox(1, 1) == before
    assert versions == {23, 24, 25, 26, 27, 28, 29}
    assert dm.inbox(1, 1) == before
    group = MeetingService(path)
    plan = dict(title="План", agenda="Объём", minutes=60, day=DAY, start="09:00", expected_version=5)
    with connect(path) as db:
        db.execute("""CREATE TRIGGER reject_meeting BEFORE INSERT ON domain_events
                      WHEN NEW.event_type='meeting.created' BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        with pytest.raises(sqlite3.IntegrityError):
            group.create(1, [1, 2], plan)
        assert not db.execute("SELECT 1 FROM capacity_entries").fetchall()
        assert db.execute("SELECT COUNT(*) FROM conversations").fetchone() == (1,)
        db.execute("DROP TRIGGER reject_meeting")
    mid = group.create(1, [1, 2], plan)
    with pytest.raises(StaleVersion):
        group.receive(mid, 1, "Новое", "b"*32)
    group.receive(mid, 1, "Встреча", "c"*32)
    assert dm.inbox(1, 1) == before


def test_budget_shared_work_and_overtime(path):
    from app.modules.management.budget import BudgetService
    from app.modules.projects.schemas import IssueCreate
    from app.modules.projects.service import IssueService

    from app.modules.planning.service import PlanningService

    budget = BudgetService(path)
    planning = PlanningService(path)
    version = planning.schedule(1)["project"]["version"]
    planning.change_schedule(1, "duration", dict(expected_version=version, issue_id=1, days=1))
    planning.capture_baseline(1, dict(expected_version=version+1))
    budget.value_baseline(1, dict(revision="1", value_1="100"), expected_day=DAY)
    plan(path, minutes=600)
    pid = ProjectService(path).create(ProjectCreate(key="PM", name="План", methodology="Kanban")).id
    company = CompanyService(path)
    for eid in (1, 2, 3):
        company.apply(pid, "join", dict(expected_version=4+eid, employee_id=eid))
    company.schedule(pid, DAY, 1, "allocation", dict(expected_version=8, minutes=100))
    company.schedule(pid, DAY, 1, "overtime", dict(expected_version=9, minutes=30))
    IssueService(path).create(pid, IssueCreate(title="Заказ", type="Task", priority="Low"))
    plan(path, pid=pid, minutes=100)
    assert budget.report(1)["resources"][0]["other_reserved"] == 100
    budget.record_expense(1, dict(source="1", category="other", amount="0.01", details="Тест"))
    SimulationService(path).advance(1, DAY, "run")
    report = budget.report(1, DAY)
    person = report["resources"][0]
    assert (person["available"], person["overtime"], person["minutes"], person["other"]) == (510, 30, 410, 100)
    assert person["utilization"] == 100
    assert report["actual"] == 410 * 3000 + 1
    assert report["evm"]["metrics"]["ac"] == report["actual"]
    assert budget.report(pid)["actual"] == 100 * 3000


def test_budget_historical_employee_name(path):
    from app.modules.management.budget import BudgetService

    budget = BudgetService(path)
    plan(path)
    SimulationService(path).advance(1, DAY, "close")
    before = budget.report(1, DAY)
    CompanyService(path).apply(1, "edit", dict(
        expected_version=5, employee_id=1, name="Новое имя", role="BE", seniority="Middle",
        rate="100", productivity=100, morale=80, fatigue=80))
    assert budget.report(1)["resources"][0]["name"] == "Новое имя"
    assert budget.report(1)["ledger"] == before["ledger"]
    assert budget.report(1, DAY)["resources"] == before["resources"]
    assert before["ledger"][0]["employee_id"] == 1
    assert before["ledger"][0]["details"] == before["resources"][0]["name"]
