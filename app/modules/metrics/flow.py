from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class FlowDay:
    day: str
    status_counts: tuple[tuple[str, int], ...]
    scope_count: int
    wip: int


@dataclass(frozen=True)
class FlowItem:
    issue_id: int
    number: int
    status: str
    blocked: bool
    lead_days: int | None
    cycle_days: int | None
    aging_days: int | None
    blocked_days: int


@dataclass(frozen=True)
class FlowReport:
    project_id: int
    start_day: str
    as_of_day: str
    days: tuple[FlowDay, ...]
    items: tuple[FlowItem, ...]
    throughput: int
    rework: int
    count_unit: str = "issues"
    duration_unit: str = "calendar_days"
    definition_version: int = 1
    workflow_version: int = 1
    source: str = "domain_events+issue_change_history"


@dataclass
class Timeline:
    created: date
    started: date | None = None
    first_done: date | None = None
    last_done: date | None = None
    last_rework: date | None = None
    blocked_since: date | None = None
    blocked_days: int = 0

    def observe(self, day, previous, status, blocked):
        if status == "in_progress" and self.started is None:
            self.started = day
        if status == "done" and previous != "done":
            if self.first_done is None:
                self.first_done = day
            else:
                self.last_rework = day
            self.last_done = day
        if blocked and self.blocked_since is None:
            self.blocked_since = day
        elif not blocked and self.blocked_since is not None:
            self.blocked_days += (day - self.blocked_since).days
            self.blocked_since = None

    def item(self, issue, start, end):
        lead = cycle = aging = None
        if issue.status == "done" and self.last_done and self.last_done >= start:
            lead = (self.last_done - self.created).days
            if self.started:
                cycle = (self.last_done - self.started).days
        if issue.category == "active" and self.started:
            aging = (end - self.started).days
        blocked = self.blocked_days
        if self.blocked_since:
            blocked += (end - self.blocked_since).days
        return FlowItem(issue.issue_id, issue.number, issue.status, issue.blocked,
                        lead, cycle, aging, blocked)
