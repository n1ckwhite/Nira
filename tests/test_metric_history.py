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
    path = tmp_path / "metrics.db"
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
