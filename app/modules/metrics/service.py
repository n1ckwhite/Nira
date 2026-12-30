import json
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.db.connection import connect
from app.modules.projects.service import NotFound

from . import repository as repo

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


def snapshot(db, pid, sid, day, cutoff):
    records = {}
    for iid, status, blocked, number, kind, changes in repo.changes(db, pid, day, cutoff):
        if number is not None and kind is not None:
            records[iid] = dict(number=number, type=kind, sp=None, planned_minutes=None,
                                parent_id=None, sprint_id=None)
        record = records[iid]
        record.update(status=status, blocked=bool(blocked))
        if changes:
            for field, (_, value) in json.loads(changes).items():
                if field in ("sp", "planned_minutes", "parent_id", "sprint_id"):
                    record[field] = value

    # Closing releases members before the close event. The frozen membership
    # and estimates take precedence even when another edit follows that day.
    closed = repo.closed_scope(db, pid, sid) if cutoff is not None else None
    parents = {record["parent_id"] for record in records.values()}
    items = []
    for iid, record in records.items():
        membership = record.pop("sprint_id")
        if closed is not None:
            if iid not in closed:
                continue
            record["status"], record["sp"] = closed[iid]
        elif sid is not None and membership != sid:
            continue
        items.append(Item(iid, category=WORKFLOW_V1[record["status"]], **record))

    counts = Counter(item.status for item in items)
    buckets = tuple((code, counts[code]) for code in WORKFLOW_V1 if counts[code])
    points = [item.sp for item in items if item.issue_id not in parents and item.type != "Epic"]
    total = sum(points) if points and None not in points else None
    source = "domain_events+issue_change_history"
    if closed is not None:
        source += "+sprint_snapshots"
    return Snapshot(pid, sid, day, tuple(items), buckets, total, source)


@dataclass(frozen=True)
class MetricsService:
    path: Path

    def report(self, project_id: int, as_of_day: str, filters=None) -> Snapshot:
        if type(project_id) is not int or not 0 < project_id < 2**63:
            raise ValueError("Invalid project")
        if not isinstance(as_of_day, str) or date.fromisoformat(as_of_day).isoformat() != as_of_day:
            raise ValueError("Expected YYYY-MM-DD")
        sid = Filters.model_validate({} if filters is None else filters).sprint_id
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
            cutoff = None
            if sid is not None:
                sprint = repo.sprint_cutoff(db, project_id, sid, as_of_day)
                if not sprint:
                    raise NotFound
                cutoff = sprint[0]
            return snapshot(db, project_id, sid, as_of_day, cutoff)
