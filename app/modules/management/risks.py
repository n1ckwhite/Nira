import json
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Row
from typing import Literal

from pydantic import Field, field_validator

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.projects import repository as projects
from app.modules.projects.schemas import Command, IssueCreate, Versioned
from app.modules.projects.service import NotFound, StaleVersion, create_issue

from . import repository as repo


class InvalidOwner(ValueError):
    pass


class Risk(Command):
    title: str = Field(min_length=1, max_length=200)
    owner_id: int = Field(gt=0, le=2**63 - 1)
    probability: int = Field(ge=1, le=5)
    impact: int = Field(ge=1, le=5)
    strategy: Literal["avoid", "mitigate", "transfer", "accept"]
    trigger: str = Field(min_length=1, max_length=1000)
    mitigation: str = Field(min_length=1, max_length=1000)
    contingency: str = Field(min_length=1, max_length=1000)

    @field_validator("owner_id", "probability", "impact", mode="before")
    @classmethod
    def integer(cls, value):
        return Versioned.positive_integer(value)


class Revision(Risk, Versioned):
    pass


def check_project(db, pid):
    db.row_factory = Row
    rows = projects.projects(db, pid)
    if not rows:
        raise NotFound
    return rows[0]


def check_open(db, pid, rid, version):
    rows = repo.risks(db, pid, rid)
    if not rows:
        raise NotFound
    risk = rows[0]
    if risk["version"] != version or risk["status"] != "open":
        raise StaleVersion
    return risk


@dataclass(frozen=True)
class RiskService:
    path: Path

    def page(self, pid, rid=None):
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            project = check_project(db, pid)
            risks = repo.risks(db, pid)
            current = next((r for r in risks if r["id"] == rid), None)
            if rid is not None and not current:
                raise NotFound
            history = repo.history(db, pid, rid) if current else []
            for entry in history:
                entry["snapshot"] = json.loads(entry.pop("payload"))
            return dict(project=project, projects=projects.projects(db), virtual_date=projects.virtual_date(db),
                        members=repo.members(db, pid), risks=risks, current=current, history=history)

    def register_risk(self, pid, data, rid=None):
        command = (Revision if rid is not None else Risk).model_validate(data)
        with unit_of_work(self.path) as db:
            check_project(db, pid)
            if rid is not None:
                check_open(db, pid, rid, command.expected_version)
            member = next((m for m in repo.members(db, pid) if m["id"] == command.owner_id), None)
            if not member:
                raise InvalidOwner
            values = command.model_dump(exclude={"owner_id", "expected_version"})
            return repo.save(db, pid, rid, dict(values, membership=member["joined_event"]))

    def realise_risk(self, pid, rid, data):
        command = Versioned.model_validate(data)
        with unit_of_work(self.path) as db:
            project = check_project(db, pid)
            risk = check_open(db, pid, rid, command.expected_version)
            description = (f"Риск №{rid} · {project['key']}\nТриггер: {risk['trigger']}\n"
                           f"План действий: {risk['contingency']}")
            issue = create_issue(db, pid, IssueCreate(title=risk["title"], type="Task",
                                                      priority="Medium", description=description))
            repo.finish(db, pid, rid, issue.id)
            return issue

    def close_risk(self, pid, rid, data):
        command = Versioned.model_validate(data)
        with unit_of_work(self.path) as db:
            check_project(db, pid)
            check_open(db, pid, rid, command.expected_version)
            repo.finish(db, pid, rid, None)
