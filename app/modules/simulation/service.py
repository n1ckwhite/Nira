from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.company import repository as company
from app.modules.company.capacity import default_minutes
from app.modules.company.schemas import Company
from app.modules.company.service import calendar_date, daily_capacity, record_command
from app.modules.projects import repository as projects
from app.modules.projects.service import NotFound, StaleVersion, create_issue, create_project

from . import events as event_rules, repository as repo
from .day import Advance, DayResult, next_workday
from .execution import execute
from .scenarios import parse_scenario

SAAS = Path(__file__).resolve().parents[3] / "scenarios" / "saas.json"


class InvalidScenario(ValueError):
    pass


def load_saas():
    try:
        with SAAS.open("rb") as source:
            raw = source.read(65537)
        return parse_scenario(raw), raw.decode("utf-8")
    except (OSError, ValueError, RecursionError) as exc:
        raise InvalidScenario from exc


def context(db, scenario, raw):
    db.row_factory = Row
    current = company.company(db, projects.WORKSPACE)
    day = projects.virtual_date(db) or scenario.start_day
    existing = next((p for p in projects.projects(db) if p["key"] == scenario.project.key), None)
    preview = sha256(f'{current["version"]}:{day}:{raw}'.encode()).hexdigest()
    return dict(scenario=scenario, company=current, virtual_date=day, preview=preview, existing=existing)


@dataclass
class ScenarioService:
    path: Path

    def preview(self):
        if not self.path.is_file():
            raise NotFound
        scenario, raw = load_saas()
        with connect(self.path) as db:
            db.execute("BEGIN")
            return context(db, scenario, raw)

    def instantiate(self, data):
        if not self.path.is_file():
            raise NotFound
        if data.keys() != {"preview"}:
            raise InvalidScenario
        scenario, raw = load_saas()
        workspace = projects.WORKSPACE
        with unit_of_work(self.path) as db:
            state = context(db, scenario, raw)
            if data["preview"] != state["preview"] or state["existing"]:
                raise StaleVersion
            day = state["virtual_date"]
            projects.initialize_workspace(db, day)
            pid = create_project(db, scenario.project).id
            current = state["company"]
            if not current["name"]:
                command = Company(name=scenario.company, expected_version=current["version"])
                record_command(db, pid, current, "company", command)
            employees = []
            for profile in scenario.team:
                result = record_command(db, pid, company.company(db, workspace), "create", profile)
                employees.append(result["employee_id"])
            issues = [create_issue(db, pid, issue).id for issue in scenario.backlog]
            event = projects.audit(db, pid, "scenario.created", dict(schema_version=scenario.schema_version,
                                   seed=scenario.seed, employees=employees, issues=issues))
            repo.save_instance(db, workspace, pid, scenario, raw, day, event)
            return pid


@dataclass(frozen=True)
class SimulationService:
    path: Path

    def home(self):
        if not self.path.is_file():
            raise NotFound
        workspace = projects.WORKSPACE
        with connect(self.path) as db:
            db.row_factory = Row
            db.execute("BEGIN")
            if not repo.has_calendar(db):
                return None
            day = projects.virtual_date(db)
            items = projects.projects(db)
            if not day or not items:
                return dict(virtual_date=day, projects=items)
            minutes = company.workdays(db, workspace, day, day).get(day, default_minutes(calendar_date(day)))
            capacity = daily_capacity(db, workspace, day, minutes)
            issues = projects.workday_issues(db, workspace)
            meetings = company.upcoming_meetings(db, workspace, day)
            events = repo.visible_events(db, workspace, recent=5)
            pending = [event for event in events if not event["outcome"]]
            recent = [event for event in events if event["outcome"]]
            return dict(
                virtual_date=day, projects=items, active=sum(p["state"] == "Active" for p in items),
                assignments=[i for i in issues if i["assignee"] == "user"],
                blockers=[i for i in issues if i["reason"]],
                deadlines=[i for i in issues if i["due_date"]],
                meetings=meetings, meeting_count=meetings[0]["total"] if meetings else 0, minutes=minutes,
                available=sum(row["available"] for row in capacity) if capacity else None,
                decisions=pending, events=recent, moves=repo.recent_moves(db, workspace, day),
            )

    def events(self):
        with connect(self.path) as db:
            db.row_factory = Row
            return repo.visible_events(db, projects.WORKSPACE)

    def resolve(self, event_id, answer, expected_day):
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            return event_rules.resolve(db, projects.WORKSPACE, event_id, answer, expected_day)

    def advance(self, workspace_id: int, expected_day: str, command_id: str) -> DayResult:
        command = Advance(workspace_id=workspace_id, expected_day=calendar_date(expected_day),
                          command_id=command_id)
        if not self.path.is_file():
            raise NotFound
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            state = repo.workspace_state(db, workspace_id)
            if not state or not state["virtual_date"]:
                raise NotFound
            prior = repo.previous_run(db, workspace_id, command_id)
            if prior:
                if prior["from_day"] != expected_day:
                    raise StaleVersion
                return DayResult(**prior)
            if state["virtual_date"] != expected_day:
                raise StaleVersion

            overrides = company.workdays(db, workspace_id, expected_day)
            overtime_day = company.next_overtime_day(db, workspace_id, expected_day)
            following = next_workday(command.expected_day, overrides, overtime_day)
            minutes = overrides.get(expected_day, default_minutes(command.expected_day))
            available = daily_capacity(db, workspace_id, expected_day, minutes)
            plans = event_rules.instances(db, workspace_id)
            fired = event_rules.run_phase(db, plans, command.expected_day, "before_work")
            execute(db, workspace_id, expected_day, available)
            fired.extend(event_rules.run_phase(db, plans, command.expected_day, "after_work"))
            snapshot = dict(day=expected_day, events=fired, workday=minutes, capacity=available,
                            projects=repo.project_snapshot(db, workspace_id))
            event_rules.skipped_days(db, plans, command.expected_day, following)
            repo.record_day(db, workspace_id, command_id, expected_day, following,
                            state["state_version"] + 1, rules=5, snapshot=snapshot)
            return DayResult(**repo.previous_run(db, workspace_id, command_id))
