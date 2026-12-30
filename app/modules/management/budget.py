from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.company import repository as calendar
from app.modules.company.capacity import CapacityError, default_minutes
from app.modules.company.schemas import parse_kopecks, rubles
from app.modules.company.service import calendar_date, daily_capacity
from app.modules.metrics.evm import evaluate
from app.modules.projects import repository as projects
from app.modules.projects.schemas import Command, Versioned
from app.modules.projects.service import NotFound

from . import budget_repository as repo
from .risks import check_project

MAX_AMOUNT = 2**63 - 1


class Conflict(ValueError):
    pass


class InvalidDay(ValueError):
    pass


def check_day(db, expected_day):
    if expected_day is not None and expected_day != projects.virtual_date(db):
        raise Conflict("Виртуальный день изменился. Проверьте дату перед сохранением.")


class Plan(Versioned):
    approved: int = Field(ge=0, le=MAX_AMOUNT)
    planned: int = Field(ge=0, le=MAX_AMOUNT)
    forecast: int | None = Field(default=None, ge=0, le=MAX_AMOUNT)

    @field_validator("approved", "planned", "forecast", mode="before")
    @classmethod
    def money(cls, value, info):
        if info.field_name == "forecast" and value in ("", None):
            return None
        return parse_kopecks(value)


class Expense(Command):
    source: str = Field(min_length=1, max_length=100)
    category: Literal["services", "equipment", "licenses", "other"]
    amount: int = Field(gt=0, le=MAX_AMOUNT)
    details: str = Field(min_length=1, max_length=500)

    @field_validator("amount", mode="before")
    @classmethod
    def money(cls, value):
        return parse_kopecks(value)


def money(value):
    if value is None:
        return "—"
    return ("−" if value < 0 else "") + rubles(abs(value)) + " ₽"


def resources(db, pid, day, today, names):
    workspace = projects.WORKSPACE
    if day == today:
        workday = calendar.workdays(db, workspace, day, day).get(day, default_minutes(calendar_date(day)))
        capacities = daily_capacity(db, workspace, day, workday)
    else:
        capacities = repo.day_capacity(db, day)
    capacity = {row["employee_id"]: row for row in capacities}
    entries = calendar.entries(db, workspace, day, day)
    own, other = Counter(), Counter()
    for eid, project_id, minutes in repo.worked(db, day):
        target = own if project_id == pid else other
        target[eid] += minutes
    people = repo.team(db, pid, day, names)
    for person in people:
        eid = person["id"]
        cap = capacity.get(eid, {})
        available = cap.get("available")
        total = own[eid] + other[eid]
        reserved = sum(item["minutes"] for item in entries.get((day, eid), [])
                       if item["kind"] == "allocation" and item["project_id"] == pid)
        person.update(minutes=own[eid], other=other[eid], available=available, overtime=cap.get("overtime"),
                      reserved=reserved, other_reserved=cap["allocation"] - reserved if cap else None,
                      utilization=round(total * 100 / available, 1) if available else None)
    return people


def totals(revisions, ledger):
    plans = {row["day"]: row for row in revisions}
    costs, categories = Counter(), Counter()
    for row in ledger:
        costs[row["day"]] += row["amount"]
        categories[row["category"]] += row["amount"]
    timeline = []
    actual = 0
    plan = remaining = variance = None
    for day in sorted(plans.keys() | costs.keys()):
        actual += costs[day]
        plan = plans.get(day, plan)
        if plan:
            remaining = plan["approved"] - actual
            variance = plan["planned"] - actual
        timeline.append(dict(day=day, planned=plan["planned"] if plan else None,
                             actual=actual, variance=variance))
    return dict(plan=plan, actual=actual, remaining=remaining, variance=variance,
                timeline=timeline, categories=categories)


def earned_value(db, pid, day, actual=None):
    baseline = repo.valued_baseline(db, pid, day)
    if baseline is None:
        return None
    if actual is None:
        actual = repo.actual_cost(db, pid, day)
    return dict(revision=baseline["revision"], valued_on=baseline["valued_on"],
                **evaluate(baseline["items"], day, actual))


class InvalidValues(ValueError):
    pass


class Valuation(Versioned):
    amounts: dict[str, int]

    @field_validator("amounts", mode="before")
    @classmethod
    def money(cls, fields):
        amounts = {key: parse_kopecks(value) for key, value in fields.items()}
        if not 0 < sum(amounts.values()) <= MAX_AMOUNT:
            raise ValueError("Invalid baseline total")
        return amounts


@dataclass(frozen=True)
class BudgetService:
    path: Path

    def revise(self, pid, data, *, expected_day=None):
        with unit_of_work(self.path) as db:
            check_project(db, pid)
            check_day(db, expected_day)
            values = Plan.model_validate(data).model_dump()
            if not repo.revise(db, pid, values):
                raise Conflict("Бюджет уже изменён. Проверьте актуальные суммы.")

    def record_expense(self, pid, data, *, expected_day=None):
        with unit_of_work(self.path) as db:
            check_project(db, pid)
            check_day(db, expected_day)
            values = Expense.model_validate(data).model_dump()
            if not repo.record_expense(db, pid, values):
                raise Conflict("Расход с таким номером уже зарегистрирован с другими данными.")

    def baseline_size(self, pid):
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            return repo.baseline_size(db, pid)

    def value_baseline(self, pid, data, *, expected_day):
        with unit_of_work(self.path) as db:
            check_project(db, pid)
            check_day(db, expected_day)
            fields = dict(data)
            command = Valuation(expected_version=fields.pop("revision", None), amounts=fields)
            pending = repo.pending_baseline(db, pid)
            if not pending or command.expected_version != pending["revision"]:
                raise Conflict("Версия Ганта изменилась или уже оценена. Проверьте базовый план.")
            keys = {f"value_{r['issue_id']}": r["issue_id"] for r in pending["rows"]}
            if command.amounts.keys() != keys.keys():
                raise InvalidValues
            amounts = {iid: command.amounts[key] for key, iid in keys.items()}
            repo.save_values(db, pid, pending["revision"], amounts)

    def report(self, pid, day=None):
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            project = check_project(db, pid)
            today = projects.virtual_date(db)
            try:
                day = today if day is None else calendar_date(day).isoformat()
            except CapacityError as exc:
                raise InvalidDay from exc
            if day > today:
                raise InvalidDay
            revisions = repo.revisions(db, pid, day)
            names = repo.profile_names(db, day)
            ledger = repo.ledger(db, pid, day, names)
            summary = totals(revisions, ledger)
            return dict(evm=earned_value(db, pid, day, summary["actual"]),
                        pending=repo.pending_baseline(db, pid) if day == today else None,
                        project=project, projects=projects.projects(db), virtual_date=today, day=day,
                        revisions=revisions, ledger=ledger, resources=resources(db, pid, day, today, names),
                        **summary)
