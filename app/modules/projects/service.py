from dataclasses import dataclass
from datetime import date
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work

from . import repository as repo
from .schemas import IssueCreate, IssueMove, ProjectCreate


class InvalidMove(Exception):
    pass


class StaleVersion(Exception):
    pass


@dataclass(frozen=True)
class Moved:
    id: int
    version: int
    event_id: int


def available_moves(issue: dict, transitions: list[dict]) -> list[dict]:
    if issue["category"] == "cancelled":
        return []
    if issue["reason"]:
        return [{"code": "unblock", "name": "Снять блокировку"}] + [
            item for item in transitions if item["category"] == "cancelled"
        ]
    if issue["category"] == "done":
        return transitions
    return transitions + [{"code": "block", "name": "Заблокировать"}]


class DuplicateKey(Exception):
    pass


class NotFound(Exception):
    pass


@dataclass(frozen=True)
class Created:
    id: int
    event_id: int
    number: int | None = None
    version: int = 1


@dataclass
class ProjectService:
    path: Path

    def create(self, data: ProjectCreate) -> Created:
        with unit_of_work(self.path) as db:
            repo.initialize_workspace(db, date.today().isoformat())
            project_id = repo.insert_project(db, data)
            if project_id is None:
                raise DuplicateKey
            repo.copy_workflow(db, project_id)
            event = repo.audit(db, project_id, "project.created", data.model_dump() | {"state": "Draft"})
            return Created(project_id, event)

    def overview(self) -> dict:
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.row_factory = Row
            return {"projects": repo.projects(db), "virtual_date": repo.virtual_date(db)}

    def detail(self, project_id: int, number: int | None = None) -> dict:
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.row_factory = Row
            projects = repo.projects(db, project_id)
            if not projects:
                raise NotFound
            day = repo.virtual_date(db)
            if day is None:
                raise RuntimeError("Missing virtual date")
            issues = repo.issues(db, project_id, number)
            if number is not None and not issues:
                raise NotFound
            if number is not None:
                issue = issues[0]
                issue["moves"] = available_moves(issue, repo.transitions(db, issue["state_id"]))
                issue["history"] = repo.issue_history(db, issue["id"], day)
            return {"project": projects[0], "issues": issues, "virtual_date": day}


@dataclass
class IssueService:
    path: Path

    def create(self, project_id: int, data: IssueCreate) -> Created:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            if not repo.projects(db, project_id):
                raise NotFound
            issue_id, number = repo.insert_issue(db, project_id, data)
            payload = data.model_dump() | {"number": number, "state": "backlog"}
            event = repo.audit(db, project_id, "issue.created", payload, issue_id)
            return Created(issue_id, event, number)

    def move(self, project_id: int, number: int, data: IssueMove) -> Moved:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            rows = repo.issues(db, project_id, number)
            if not rows:
                raise NotFound
            issue = rows[0]
            if issue["version"] != data.expected_version:
                raise StaleVersion
            options = available_moves(issue, repo.transitions(db, issue["state_id"]))
            target = next((item for item in options if item["code"] == data.target), None)
            if target is None or bool(data.reason) != (data.target == "block"):
                raise InvalidMove
            day = repo.virtual_date(db)
            if day is None:
                raise RuntimeError("Missing virtual date")
            state_id = target.get("id", issue["state_id"])
            if not repo.apply_move(db, project_id, issue, state_id, data.reason, day):
                raise StaleVersion
            version = issue["version"] + 1
            event_type = {"block": "issue.blocked", "unblock": "issue.unblocked"}.get(
                data.target, "issue.moved")
            payload = {"from": issue["code"], "to": data.target if "id" in target else issue["code"],
                       "version": version, "blocked": bool(data.reason), "reason": data.reason}
            event = repo.audit(db, project_id, event_type, payload, issue["id"])
            return Moved(issue["id"], version, event)
