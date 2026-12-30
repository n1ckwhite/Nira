import pytest

from app.modules.planning.domain import InvalidDependency
from app.modules.planning.gantt import calendar_plan


def test_workdays_inclusive_finish_milestone_and_lag():
    plan, paths = calendar_plan("2026-01-02", {1: 2, 2: 0, 3: 1}, {(1, 2): 0, (2, 3): 1})
    assert paths == [[1, 2, 3]]
    assert plan[1]["start"] == "2026-01-02"
    assert plan[1]["finish"] == "2026-01-05"
    assert plan[2]["start"] == plan[2]["finish"] == "2026-01-06"
    assert plan[2]["milestone"] and plan[3]["start"] == "2026-01-07"
    assert plan[2]["links"] == [(1, 0, True)]
    assert calendar_plan("2026-01-03", {1: 1}, {})[0][1]["start"] == "2026-01-05"


def test_unrepresentable_schedule():
    with pytest.raises(InvalidDependency):
        calendar_plan("2026-01-01", {1: 2**63 - 1}, {})


def test_company_holidays_and_working_weekends():
    overrides = {"2026-01-02": 0, "2026-01-03": 240, "2026-01-05": 0}
    plan, _ = calendar_plan("2026-01-02", {1: 2, 2: 1}, {(1, 2): 0}, overrides)
    assert plan[1]["start"] == "2026-01-03"
    assert plan[1]["finish"] == "2026-01-06"
    assert plan[2]["start"] == "2026-01-07"
