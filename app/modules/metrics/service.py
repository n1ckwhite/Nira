import json
from collections import Counter
from dataclasses import dataclass
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.db.connection import connect
from app.modules.projects.service import NotFound

from . import repository as repo
from .flow import FlowDay, FlowReport, Timeline

MAX_FLOW_DAYS = 366

# Semantic mapping copied by project creation from migration 001. WIP limits
# and display settings do not change the meaning of historical status codes.
WORKFLOW_V1 = {"backlog": "pending", "todo": "pending", "in_progress": "active",
               "code_review": "active", "qa": "active", "done": "done", "cancelled": "cancelled"}


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sprint_id: int | None = Field(default=None, gt=0, le=2**63 - 1)


@dataclass(frozen=True)
class Item:
    issue_id: int
    number: int
    type: str
    status: str
    category: str
    blocked: bool
    sp: int | None
    planned_minutes: int | None
    parent_id: int | None


@dataclass(frozen=True)
class Snapshot:
    project_id: int
    sprint_id: int | None
    as_of_day: str
    items: tuple[Item, ...]
    status_counts: tuple[tuple[str, int], ...]
    total_sp: int | None
    source: str
    definition_version: int = 1
    workflow_version: int = 1
    status_unit: str = "issues"
    estimate_unit: str = "SP"


def replay(rows, days, observe=None):
    """Advance a single project history cursor through ascending calendar days."""
    records = {}
    row = next(rows, None)
    for day in days:
        while row is not None and row[0] <= day:
            _, iid, status, blocked, number, kind, changes = row
            if number is not None and kind is not None:
                records[iid] = dict(number=number, type=kind, sp=None, planned_minutes=None,
                                    parent_id=None, sprint_id=None)
            record = records[iid]
            if observe is not None:
                observe(row[0], iid, record.get("status"), status, bool(blocked))
            record.update(status=status, blocked=bool(blocked))
            if changes:
                for field, (_, value) in json.loads(changes).items():
                    if field in ("sp", "planned_minutes", "parent_id", "sprint_id"):
                        record[field] = value
            row = next(rows, None)
        yield day, records


def scope(records, sid, closed):
    parents = {record["parent_id"] for record in records.values()}
    for iid, record in records.items():
        if closed is not None:
            if iid not in closed:
                continue
        elif sid is not None and record["sprint_id"] != sid:
            continue
        values = record.copy()
        del values["sprint_id"]
        if closed is not None:
            values["status"], values["sp"] = closed[iid]
        leaf = iid not in parents and values["type"] != "Epic"
        yield Item(iid, category=WORKFLOW_V1[values["status"]], **values), leaf


def snapshot(db, pid, sid, day, cutoff, *, frozen):
    _, records = next(replay(repo.changes(db, pid, day, cutoff), [day]))
    closed = repo.closed_scope(db, pid, sid) if frozen else None
    members = list(scope(records, sid, closed))
    items = tuple(item for item, _ in members)
    counts = Counter(item.status for item in items)
    buckets = tuple((code, counts[code]) for code in WORKFLOW_V1 if counts[code])
    points = [item.sp for item, leaf in members if leaf]
    total = sum(points) if points and None not in points else None
    source = "domain_events+issue_change_history"
    if closed is not None:
        source += "+sprint_snapshots"
    return Snapshot(pid, sid, day, items, buckets, total, source)


@dataclass(frozen=True)
class MetricsService:
    path: Path

    @contextmanager
    def _read(self, project_id, as_of_day):
        if type(project_id) is not int or not 0 < project_id < 2**63:
            raise ValueError("Invalid project")
        if not isinstance(as_of_day, str) or date.fromisoformat(as_of_day).isoformat() != as_of_day:
            raise ValueError("Expected YYYY-MM-DD")
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            project = repo.project_day(db, project_id)
            if not project:
                raise NotFound
            if project[0] is None or as_of_day > project[0]:
                raise ValueError("Future virtual day")
            yield db

    def report(self, project_id: int, as_of_day: str, filters=None) -> Snapshot:
        sid = Filters.model_validate({} if filters is None else filters).sprint_id
        with self._read(project_id, as_of_day) as db:
            cutoff = None
            if sid is not None:
                sprint = repo.sprint_cutoff(db, project_id, sid, as_of_day)
                if not sprint:
                    raise NotFound
                cutoff = sprint[0]
            return snapshot(db, project_id, sid, as_of_day, cutoff, frozen=cutoff is not None)

    def flow(self, project_id: int, start_day: str, as_of_day: str) -> FlowReport:
        if not isinstance(start_day, str) or date.fromisoformat(start_day).isoformat() != start_day:
            raise ValueError("Expected YYYY-MM-DD")
        with self._read(project_id, as_of_day) as db:
            return self.flow_in_transaction(db, project_id, start_day, as_of_day)

    @staticmethod
    def flow_in_transaction(db, project_id, start_day, as_of_day) -> FlowReport:
        """Use the caller's validated report period and project snapshot."""
        if start_day > as_of_day:
            raise ValueError("Invalid period")
        start, end = date.fromisoformat(start_day), date.fromisoformat(as_of_day)
        day_count = (end - start).days + 1
        if day_count > MAX_FLOW_DAYS:
            raise ValueError(f"Flow period cannot exceed {MAX_FLOW_DAYS} calendar days")
        timelines = {}
        counts = Counter()

        def observe(day, iid, previous, status, blocked):
            when = date.fromisoformat(day)
            if previous is None:
                timelines[iid] = Timeline(when)
            else:
                counts[previous] -= 1
            counts[status] += 1
            timelines[iid].observe(when, previous, status, blocked)

        # Include events before the window and transitions within a single day.
        rows = repo.changes(db, project_id, as_of_day, None)
        days = ((start + timedelta(days=i)).isoformat() for i in range(day_count))
        points = []
        for day, records in replay(rows, days, observe):
            buckets = tuple((code, counts[code]) for code in WORKFLOW_V1)
            wip = sum(n for code, n in buckets if WORKFLOW_V1[code] == "active")
            points.append(FlowDay(day, buckets, len(records), wip))

        items = []
        throughput = rework = 0
        for issue, leaf in scope(records, None, None):
            timeline = timelines[issue.issue_id]
            items.append(timeline.item(issue, start, end))
            if leaf and timeline.first_done and timeline.first_done >= start:
                throughput += 1
            if leaf and timeline.last_rework and timeline.last_rework >= start:
                rework += 1
        return FlowReport(project_id, start_day, as_of_day, tuple(points), tuple(items),
                          throughput, rework)

    def scrum(self, project_id: int, sprint_id: int, as_of_day: str) -> "ScrumReport":
        sid = Filters(sprint_id=sprint_id).sprint_id
        if sid is None:
            raise ValueError("Expected sprint")
        with self._read(project_id, as_of_day) as db:
            period = repo.sprint_period(db, project_id, sid, as_of_day)
            if not period:
                raise NotFound
            goal, end, started, start_event, closed, cutoff = period
            baseline = None
            points = []
            velocity = None
            if started:
                # The stored planning baseline includes parents. Rebuild the leaf
                # scope at start, before any later edits on the same day.
                initial = snapshot(db, project_id, sid, started, start_event, frozen=False)
                baseline = initial.total_sp
                last = closed or as_of_day
                frozen = repo.closed_scope(db, project_id, sid) if closed else None
                start = date.fromisoformat(started)
                span = (date.fromisoformat(end) - start).days
                length = (date.fromisoformat(last) - start).days + 1
                days = ((start + timedelta(days=i)).isoformat() for i in range(length))
                rows = repo.changes(db, project_id, last, cutoff)
                for index, (day, records) in enumerate(replay(rows, days)):
                    members = scope(records, sid, frozen if day == closed else None)
                    leaves = [item for item, leaf in members if leaf]
                    ideal = None
                    if baseline is not None:
                        ideal = baseline * max(span - index, 0) / span if span else 0
                    points.append(scrum_day(day, leaves, ideal))
                    if day == closed and any(item.sp is not None for item in leaves):
                        velocity = sum(row[0] for row in repo.credits(db, project_id, sid))
            return ScrumReport(project_id, sid, as_of_day, goal, started, end, closed,
                               baseline, velocity, tuple(points))


@dataclass(frozen=True)
class ScrumDay:
    day: str
    scope_sp: int | None
    done_sp: int | None
    remaining_sp: int | None
    ideal_sp: float | None


def scrum_day(day, leaves, ideal):
    if not leaves or any(item.sp is None for item in leaves):
        return ScrumDay(day, None, None, None, ideal)
    total = sum(item.sp for item in leaves)
    done = sum(item.sp for item in leaves if item.status == "done")
    remaining = sum(item.sp for item in leaves if item.category in ("pending", "active"))
    return ScrumDay(day, total, done, remaining, ideal)


@dataclass(frozen=True)
class ScrumReport:
    project_id: int
    sprint_id: int
    as_of_day: str
    goal: str
    started: str | None
    planned_end: str
    closed: str | None
    baseline_sp: int | None
    velocity_sp: int | None
    days: tuple[ScrumDay, ...]
    unit: str = "SP"
    definition_version: int = 1
    workflow_version: int = 1
    source: str = "sprints+domain_events+issue_change_history+sprint_snapshots"
