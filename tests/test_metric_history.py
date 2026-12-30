from dataclasses import FrozenInstanceError

import pytest

from app.db.connection import connect
from app.db.migrate import migrate
from app.modules.metrics.service import MetricsService
from app.modules.projects.schemas import (BacklogEdit, IssueCreate, IssueDetails, IssueMove, ProjectCreate,
                                          SprintMember, SprintPlan, Versioned)
from app.modules.projects.service import IssueService, NotFound, ProjectService, SprintService

DAY = "2032-05-03"
NEXT = "2032-05-04"
TASK = IssueCreate(title="Проверка", type="Task", priority="High")


def set_day(path, day):
    with connect(path) as db:
        db.execute("UPDATE workspaces SET virtual_date=? WHERE id=1", (day,))


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "nira.sqlite3"
    migrate(path)
    with connect(path) as db:
        db.execute("INSERT INTO workspaces(id,name,virtual_date) VALUES (1,'NIRA',?)", (DAY,))
    for key in ("ONE", "TWO"):
        ProjectService(path).create(ProjectCreate(key=key, name=key, methodology="Scrum"))
    return path


def estimate(issues, version, points, hours):
    issues.refine(1, 1, BacklogEdit(expected_version=version, sp=points, hours=hours,
                                    rank=1, epic_id=None, priority="High"))


def test_empty_and_invalid_scope(path):
    report = MetricsService(path).report
    empty = report(1, DAY)
    assert empty.items == () and empty.status_counts == () and empty.total_sp is None
    assert empty.definition_version == empty.workflow_version == 1
    with pytest.raises(NotFound):
        report(3, DAY)
    for day in (NEXT, "2032-02-31", "20320503", None):
        with pytest.raises(ValueError):
            report(1, day)
    for filters in ({"sprint_id": True}, {"sprint_id": 0}, {"unknown": 1}):
        with pytest.raises(ValueError):
            report(1, DAY, filters)


def test_as_of_estimates_status_and_scope(path):
    issues = IssueService(path)
    issues.create(2, TASK)
    issues.create(1, TASK)
    report = MetricsService(path).report
    assert report(1, DAY).total_sp is None
    estimate(issues, 1, 0, "1:30")
    issues.move(1, 1, IssueMove(expected_version=2, target="todo"))
    issues.move(1, 1, IssueMove(expected_version=3, target="in_progress"))
    first = report(1, DAY)
    assert first.total_sp == 0 and first.items[0].planned_minutes == 90
    assert first.status_counts == (("in_progress", 1),)
    assert first.items[0].category == "active"
    with pytest.raises(FrozenInstanceError):
        first.items[0].sp = 10
    set_day(path, NEXT)
    estimate(issues, 4, 5, None)
    estimate(issues, 5, None, "0")
    issues.create(1, TASK)
    issues.move(1, 2, IssueMove(expected_version=1, target="cancelled"))
    latest = report(1, NEXT)
    assert latest.items[0].sp is None and latest.items[0].planned_minutes == 0
    assert latest.status_counts == (("in_progress", 1), ("cancelled", 1))
    assert MetricsService(path).report(1, DAY) == first
    assert report(1, "2032-05-02").items == ()


def test_sprint_history_and_same_day_reopen(path):
    issues, sprints = IssueService(path), SprintService(path)
    issues.create(1, TASK)
    estimate(issues, 1, 3, "1")
    sid = sprints.plan(1, SprintPlan(goal="Цель", start_date=DAY, end_date="2032-05-20"))
    filters = {"sprint_id": sid}
    report = MetricsService(path).report
    with pytest.raises(NotFound):
        report(2, DAY, filters)
    for version, add in enumerate((True, False, True), 1):
        sprints.change_scope(1, sid, SprintMember(expected_version=version, number=1,
                                                 issue_version=version + 1), add=add)
        assert len(report(1, DAY, filters).items) == int(add)
    sprints.start(1, sid, Versioned(expected_version=4))
    set_day(path, NEXT)
    estimate(issues, 5, 5, "2")
    for version, target in enumerate(("todo", "in_progress", "code_review", "qa", "done"), 6):
        issues.move(1, 1, IssueMove(expected_version=version, target=target))
    sprints.close(1, sid, Versioned(expected_version=11))
    issues.move(1, 1, IssueMove(expected_version=12, target="in_progress"))
    estimate(issues, 13, 8, "3")
    before = report(1, DAY, filters)
    assert before.total_sp == 3 and before.items[0].status == "backlog"
    closed = report(1, NEXT, filters)
    assert closed.total_sp == 5 and closed.items[0].status == "done"
    assert closed.items[0].planned_minutes == 120
    assert report(1, NEXT).total_sp == 8 and report(1, NEXT).items[0].status == "in_progress"


def test_historical_leaf_estimates_and_blocking(path):
    issues = IssueService(path)
    parent = issues.create(1, TASK)
    estimate(issues, 1, 3, "1")
    issues.create(1, TASK)
    issues.refine(1, 2, BacklogEdit(expected_version=1, sp=5, hours=None,
                                   priority="High", rank=2, epic_id=None))
    issues.move(1, 2, IssueMove(expected_version=2, target="block", reason="Зависимость"))
    set_day(path, NEXT)
    issues.move(1, 2, IssueMove(expected_version=3, target="unblock"))
    issues.edit_details(1, 2, IssueDetails(expected_version=4, parent_id=parent.id,
                                          title=TASK.title, description="", priority="High",
                                          acceptance_criteria="", labels="", start_date=None,
                                          due_date=None, predecessors=""))
    report = MetricsService(path).report
    first, second = report(1, DAY), report(1, NEXT)
    assert first.total_sp == 8 and second.total_sp == 5
    assert first.items[1].blocked and not second.items[1].blocked
    assert first.status_counts == second.status_counts == (("backlog", 2),)


def finish(issues, number, version, *, reopened=False):
    stages = ("code_review", "qa", "done")
    if not reopened:
        stages = ("todo", "in_progress") + stages
    for v, target in enumerate(stages, version):
        issues.move(1, number, IssueMove(expected_version=v, target=target))


def test_scrum_daily_fixture_and_frozen_velocity(path):
    issues, sprints = IssueService(path), SprintService(path)
    sid = sprints.plan(1, SprintPlan(goal="Поиск", start_date=DAY, end_date="2032-05-07"))
    for number, points in enumerate((3, 5, 2), 1):
        issues.create(1, TASK)
        issues.refine(1, number, BacklogEdit(expected_version=1, sp=points, hours=None,
                                            priority="High", rank=number, epic_id=None))
    for n in (1, 2):
        sprints.change_scope(1, sid, SprintMember(expected_version=n, number=n, issue_version=2), add=True)
    sprints.start(1, sid, Versioned(expected_version=3))
    finish(issues, 1, 3)
    report = MetricsService(path).scrum
    first = report(1, sid, DAY)
    assert first.goal == "Поиск" and first.baseline_sp == 8 and first.velocity_sp is None
    assert first.days[0].remaining_sp == 5 and first.days[0].ideal_sp == 8
    set_day(path, NEXT)
    sprints.change_scope(1, sid, SprintMember(expected_version=9, number=3, issue_version=2), add=True)
    point = report(1, sid, NEXT).days[-1]
    assert (point.scope_sp, point.done_sp, point.remaining_sp, point.ideal_sp) == (10, 3, 7, 6)
    set_day(path, "2032-05-06")
    finish(issues, 2, 3)
    sprints.close(1, sid, Versioned(expected_version=15))
    issues.move(1, 1, IssueMove(expected_version=9, target="in_progress"))
    assert report(1, sid, DAY) == first
    set_day(path, "2032-05-07")
    closed = MetricsService(path).scrum(1, sid, "2032-05-07")
    assert closed.velocity_sp == 8 and closed.closed == "2032-05-06"
    assert [d.remaining_sp for d in closed.days] == [5, 7, 7, 2]
    assert closed.days[-1].done_sp == 8
    other = sprints.plan(1, SprintPlan(goal="Доработка", start_date="2032-05-07", end_date="2032-05-09"))
    sprints.change_scope(1, other, SprintMember(expected_version=1, number=1, issue_version=10), add=True)
    sprints.start(1, other, Versioned(expected_version=2))
    finish(issues, 1, 11, reopened=True)
    sprints.close(1, other, Versioned(expected_version=6))
    rework = report(1, other, "2032-05-07")
    assert rework.days[0].done_sp == 3 and rework.velocity_sp == 0
    assert report(1, sid, "2032-05-07") == closed


def test_scrum_empty_unknown_and_reopen(path):
    issues, sprints = IssueService(path), SprintService(path)
    sid = sprints.plan(1, SprintPlan(goal="Цель", start_date=DAY, end_date=NEXT))
    report = MetricsService(path).scrum
    assert report(1, sid, DAY).days == ()
    with pytest.raises(NotFound):
        report(2, sid, DAY)
    with pytest.raises(ValueError):
        report(1, sid, NEXT)
    with pytest.raises(ValueError):
        report(1, True, DAY)
    sprints.start(1, sid, Versioned(expected_version=1))
    assert report(1, sid, DAY).days[0].scope_sp is None
    issues.create(1, TASK)
    sprints.change_scope(1, sid, SprintMember(expected_version=2, number=1, issue_version=1), add=True)
    assert report(1, sid, DAY).days[0].remaining_sp is None
    estimate(issues, 2, 3, None)
    finish(issues, 1, 3)
    set_day(path, NEXT)
    issues.move(1, 1, IssueMove(expected_version=8, target="in_progress"))
    result = report(1, sid, NEXT)
    assert result.baseline_sp is None
    assert [(d.done_sp, d.remaining_sp) for d in result.days] == [(3, 0), (0, 3)]


def test_scrum_late_start_zero_and_cancellation(path):
    issues, sprints = IssueService(path), SprintService(path)
    sid = sprints.plan(1, SprintPlan(goal="Проверка", start_date=DAY, end_date=NEXT))
    report = MetricsService(path).scrum
    with pytest.raises(NotFound):
        report(1, sid, "2032-05-02")
    issues.create(1, TASK)
    estimate(issues, 1, 0, None)
    sprints.change_scope(1, sid, SprintMember(expected_version=1, number=1, issue_version=2), add=True)
    set_day(path, NEXT)
    sprints.start(1, sid, Versioned(expected_version=2))
    estimate(issues, 3, 5, None)
    issues.move(1, 1, IssueMove(expected_version=4, target="cancelled"))
    sprints.close(1, sid, Versioned(expected_version=5))
    planned = report(1, sid, DAY)
    assert planned.days == () and planned.baseline_sp is None and planned.closed is None
    result = report(1, sid, NEXT)
    assert result.baseline_sp == result.velocity_sp == 0
    point, = result.days
    assert point.scope_sp == 5 and point.done_sp == point.remaining_sp == point.ideal_sp == 0


def test_scrum_baseline_counts_only_leaves_at_start(path):
    issues, sprints = IssueService(path), SprintService(path)
    sid = sprints.plan(1, SprintPlan(goal="Иерархия", start_date=DAY, end_date=NEXT))
    parent = issues.create(1, TASK)
    estimate(issues, 1, 5, None)
    issues.create(1, TASK)
    issues.refine(1, 2, BacklogEdit(expected_version=1, sp=3, hours=None,
                                   priority="High", rank=2, epic_id=None))
    issues.edit_details(1, 2, IssueDetails(expected_version=2, parent_id=parent.id,
                                          title=TASK.title, description="", priority="High",
                                          acceptance_criteria="", labels="", start_date=None,
                                          due_date=None, predecessors=""))
    for number in (1, 2):
        member = SprintMember(expected_version=number, number=number, issue_version=number + 1)
        sprints.change_scope(1, sid, member, add=True)
    sprints.start(1, sid, Versioned(expected_version=3))
    active = MetricsService(path).scrum(1, sid, DAY)
    point, = active.days
    assert active.baseline_sp == point.ideal_sp == point.remaining_sp == 3

    issues.refine(1, 2, BacklogEdit(expected_version=4, sp=8, hours=None,
                                   priority="High", rank=2, epic_id=None))
    sprints.close(1, sid, Versioned(expected_version=5))
    closed = MetricsService(path).scrum(1, sid, DAY)
    assert closed.baseline_sp == closed.days[0].ideal_sp == 3
    assert closed.days[0].remaining_sp == 8


def test_flow_daily_cohort_and_blocked_intervals(path):
    issues = IssueService(path)
    flow = MetricsService(path).flow
    for _ in range(3):
        issues.create(1, TASK)
    issues.move(1, 1, IssueMove(expected_version=1, target="todo"))
    issues.move(1, 2, IssueMove(expected_version=1, target="cancelled"))
    set_day(path, NEXT)
    issues.move(1, 1, IssueMove(expected_version=2, target="in_progress"))
    issues.move(1, 1, IssueMove(expected_version=3, target="block", reason="Доступ"))
    set_day(path, "2032-05-06")
    issues.move(1, 1, IssueMove(expected_version=4, target="unblock"))
    issues.move(1, 1, IssueMove(expected_version=5, target="code_review"))
    issues.move(1, 1, IssueMove(expected_version=6, target="block", reason="Проверка"))
    set_day(path, "2032-05-07")
    pending = flow(1, DAY, "2032-05-07")
    assert [day.wip for day in pending.days] == [0, 1, 1, 1, 1]
    assert all(sum(dict(day.status_counts).values()) == day.scope_count == 3 for day in pending.days)
    assert dict(pending.days[-1].status_counts)["cancelled"] == 1
    assert pending.items[0].aging_days == pending.items[0].blocked_days == 3
    assert pending.items[0].cycle_days is None and pending.items[2].aging_days is None
    issues.move(1, 1, IssueMove(expected_version=7, target="unblock"))
    issues.move(1, 1, IssueMove(expected_version=8, target="qa"))
    set_day(path, "2032-05-08")
    issues.move(1, 1, IssueMove(expected_version=9, target="done"))
    report = flow(1, "2032-05-07", "2032-05-08")
    assert [day.wip for day in report.days] == [1, 0]
    assert report.throughput == 1 and report.rework == 0
    item = report.items[0]
    assert (item.lead_days, item.cycle_days, item.blocked_days, item.aging_days) == (5, 4, 3, None)


def test_flow_reacceptance_and_historical_cohort(path):
    issues = IssueService(path)
    issues.create(1, TASK)
    finish(issues, 1, 1)
    flow = MetricsService(path).flow
    first = flow(1, DAY, DAY)
    assert first.items[0].lead_days == first.items[0].cycle_days == 0
    set_day(path, NEXT)
    issues.move(1, 1, IssueMove(expected_version=6, target="in_progress"))
    reopened = flow(1, DAY, NEXT)
    assert reopened.items[0].lead_days is None and reopened.items[0].aging_days == 1
    finish(issues, 1, 7, reopened=True)
    again = flow(1, NEXT, NEXT)
    assert again.throughput == 0 and again.rework == 1
    assert again.items[0].lead_days == again.items[0].cycle_days == 1
    assert MetricsService(path).flow(1, DAY, DAY) == first
    issues.move(1, 1, IssueMove(expected_version=10, target="in_progress"))
    finish(issues, 1, 11, reopened=True)
    total = flow(1, DAY, NEXT)
    assert total.throughput == total.rework == 1
    assert total.days[0] == first.days[0]
    assert total.days[-1].scope_count == 1
    assert flow(2, DAY, NEXT).items == ()


def test_flow_empty_and_invalid_period(path):
    flow = MetricsService(path).flow
    empty = flow(1, DAY, DAY)
    assert empty.throughput == empty.rework == empty.days[0].wip == 0
    with pytest.raises(ValueError):
        flow(1, "20320503", DAY)
    with pytest.raises(ValueError):
        flow(1, NEXT, DAY)
    with pytest.raises(ValueError):
        flow(1, DAY, NEXT)
    with pytest.raises(NotFound):
        flow(3, DAY, DAY)


def test_flow_limits_inclusive_period(path):
    flow = MetricsService(path).flow
    assert len(flow(1, "2031-05-04", DAY).days) == 366
    for start in ("2031-05-03", "0001-01-01"):
        with pytest.raises(ValueError, match="366"):
            flow(1, start, DAY)


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(path):
    import httpx

    from app.config import Settings
    from app.main import create_app

    transport = httpx.ASGITransport(app=create_app(Settings(path.parent)))
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as session:
        yield session


@pytest.mark.anyio
async def test_reports_flow_history_and_filters(client, path):
    url = "/projects/1/reports"
    empty = await client.get(url)
    assert empty.status_code == 200 and "Нет задач" in empty.text and "<svg" not in empty.text
    assert 'href="/projects/2/reports' in empty.text
    issues = IssueService(path)
    issues.create(1, TASK)
    set_day(path, NEXT)
    finish(issues, 1, 1)
    past = await client.get(url, params={"start": DAY, "end": DAY}, headers={"HX-Request": "true"})
    assert past.status_code == 200 and "<html" not in past.text
    assert "<svg" in past.text and "<table" in past.text and "ONE-1" in past.text
    assert "Throughput</dt><dd>0" in past.text and "Lead time" in past.text
    current = await client.get(url)
    assert "Throughput</dt><dd>1" in current.text
    assert "<td>1</td><td>0</td><td>—</td><td>0</td>" in current.text
    for query in ("start=0001-01-01", "end=2033-01-01", "start=bad", "start=20320503",
                  "end=2032-05-01&start=2032-05-02", "end=&end=2032-05-03"):
        response = await client.get(f"{url}?{query}", headers={"HX-Request": "true"})
        assert response.status_code == 422 and 'role="alert"' in response.text
    assert (await client.get("/projects/999/reports")).status_code == 404


@pytest.mark.anyio
async def test_reports_sprint_scope_and_methodology(client, path):
    ProjectService(path).create(ProjectCreate(key="KAN", name="Поток", methodology="Kanban"))
    assert 'name="sprint"' not in (await client.get("/projects/3/reports")).text
    sprints = SprintService(path)
    sid = sprints.plan(1, SprintPlan(goal="Поиск", start_date=DAY, end_date="2032-05-07"))
    url = f"/projects/1/reports?sprint={sid}"
    assert (await client.get(f"/projects/2/reports?sprint={sid}")).status_code == 404
    assert (await client.get(f"/projects/3/reports?sprint={sid}")).status_code == 404
    earlier = await client.get(url + "&end=2032-05-02")
    assert earlier.status_code == 200 and "ещё не запланирован" in earlier.text
    assert "Поиск" not in earlier.text
    assert "Спринт ещё не начался" in (await client.get(url)).text
    issues = IssueService(path)
    issues.create(1, TASK)
    estimate(issues, 1, 5, None)
    sprints.change_scope(1, sid, SprintMember(expected_version=1, number=1, issue_version=2), add=True)
    sprints.start(1, sid, Versioned(expected_version=2))
    active = await client.get(url)
    assert "Поиск" in active.text and "Velocity</dt><dd>—" in active.text
    assert "Burndown" in active.text and "Burnup" in active.text and "<svg" in active.text
    assert "после старта спринта и последнего включения задачи в него" in active.text
    assert active.text.count(f"{DAY} · Осталось / Идеальный остаток · 5 SP") == 1
    assert f"{DAY} · Объём · 5 SP" in active.text
    assert f"{DAY} · Принято · 0 SP" in active.text
    set_day(path, NEXT)
    finish(issues, 1, 3)
    sprints.close(1, sid, Versioned(expected_version=8))
    closed = await client.get(url + "&start=" + NEXT, headers={"HX-Request": "true"})
    assert "Velocity</dt><dd>5 SP" in closed.text and "<table" in closed.text
    assert closed.text.count(f"{NEXT} · Объём / Принято · 5 SP") == 1
    assert f"<th scope=\"row\">{DAY}" not in closed.text
    assert "Velocity</dt><dd>—" in (await client.get(url + "&end=" + DAY)).text


def test_report_chart_breaks_at_missing_estimates():
    from app.modules.metrics.reports import trend
    from app.modules.metrics.service import ScrumDay

    days = [ScrumDay(DAY, 3, 0, 3, 3), ScrumDay(NEXT, None, None, None, 2),
            ScrumDay("2032-05-05", 3, 3, 0, 1)]
    top, (actual, ideal) = trend(days, ("remaining_sp", "ideal_sp"))
    assert top == 3 and actual[0].count("M") == 2 and "L" not in actual[0]
    assert actual[1][-1][-1] == 0 and ideal[0].count("L") == 2
