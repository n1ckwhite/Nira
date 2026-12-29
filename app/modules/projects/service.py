from dataclasses import dataclass
from datetime import date
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work

from . import repository as repo
from .schemas import IssueCreate, ProjectCreate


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
            issues = repo.issues(db, project_id, number)
            if number is not None and not issues:
                raise NotFound
            return {"project": projects[0], "issues": issues, "virtual_date": repo.virtual_date(db)}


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
