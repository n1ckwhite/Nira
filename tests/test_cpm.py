import pytest

from app.modules.planning.service import PlanningService
from app.modules.planning.domain import InvalidDependency


def test_cpm_metrics_fixture():
    plan = PlanningService.compute_cpm(dict(A=2, B=3, C=1, D=2),
                                       {("A", "B"): 0, ("A", "C"): 0, ("B", "D"): 0, ("C", "D"): 0})
    assert plan["horizon"] == 7
    assert plan["times"]["C"] == dict(es=2, ef=3, ls=4, lf=5, float=2)
    assert plan["critical"] == {("A", "B"), ("B", "D")}
    assert list(plan["paths"]) == [["A", "B", "D"]]


def test_parallel_paths_lag_milestone_and_loose_edge():
    plan = PlanningService.compute_cpm({4: 0, 3: 2, 2: 1, 1: 1, 5: 1},
                                       {(1, 4): 0, (1, 3): 0, (1, 2): 1, (2, 4): 0, (3, 4): 0})
    assert plan["horizon"] == 3
    assert plan["times"][5]["float"] == 2
    assert (1, 4) not in plan["critical"]
    assert list(plan["paths"]) == [[1, 2, 4], [1, 3, 4]]
    assert PlanningService.compute_cpm({}, {})["horizon"] == 0


@pytest.mark.parametrize("edges", [{(1, 1): 0}, {(1, 2): 0, (2, 1): 0}, {(1, 3): 0}, {(1, 2): -1}])
def test_invalid_network(edges):
    with pytest.raises(InvalidDependency):
        PlanningService.compute_cpm({1: 2, 2: 0}, edges)
