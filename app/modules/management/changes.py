from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, field_validator

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.projects import repository as projects
from app.modules.projects.schemas import IssueCreate, Versioned
from app.modules.projects.service import NotFound, StaleVersion, create_issue

from . import change_repository as repo
from .risks import check_project

Identifier = Annotated[int, Field(gt=0, le=2**63 - 1), BeforeValidator(Versioned.positive_integer)]
Score = Annotated[int, Field(ge=1, le=5), BeforeValidator(Versioned.positive_integer)]
Text = Annotated[str, Field(min_length=1, max_length=1000)]


class InvalidChange(ValueError):
    pass


class Command(Versioned):
    expected_day: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class Stakeholder(Command):
    name: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=120)
    influence: Score
    interest: Score
    approval: Literal["yes", "no"]
    channel: str = Field(min_length=1, max_length=120)
    cadence: str = Field(min_length=1, max_length=200)


class RequestChange(Command):
    title: str = Field(min_length=1, max_length=200)
    requester: Identifier
    approver: Identifier
    requirement: Identifier | None = None
    reason: Text
    scope: Text
    impact: Text

    @field_validator("requirement", mode="before")
    @classmethod
    def optional_requirement(cls, value):
        return None if value == "" else value


class Decision(Command):
    request_id: Identifier
    outcome: Literal["approved", "rejected"]
    rationale: Text


class Contact(Command):
    request_id: Identifier
    stakeholder: Identifier
    summary: Text


COMMANDS = dict(register=Stakeholder, submit=RequestChange, decide=Decision, contact=Contact)


@dataclass(frozen=True)
class ChangeService:
    path: Path

    def page(self, pid):
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            project = check_project(db, pid)
            people = repo.stakeholders(db, pid)
            return dict(project=project, virtual_date=projects.virtual_date(db), people=people,
                        approvers={k: v for k, v in people.items() if v["approval"] == "yes"},
                        requirements=repo.requirements(db, pid), requests=repo.requests(db, pid),
                        baseline=repo.baseline(db, pid))

    def apply(self, pid, action, data):
        if action not in COMMANDS or not self.path.is_file():
            raise NotFound
        cmd = COMMANDS[action].model_validate(data)
        values = cmd.model_dump(exclude={"expected_day", "expected_version"})
        with unit_of_work(self.path) as db:
            project = check_project(db, pid)
            if project["version"] != cmd.expected_version or projects.virtual_date(db) != cmd.expected_day:
                raise StaleVersion
            people = repo.stakeholders(db, pid)
            if action == "register":
                if any(p["name"].casefold() == cmd.name.casefold() for p in people.values()):
                    raise InvalidChange("Такое имя уже есть в реестре. Уточните имя.")
                repo.register(db, pid, values)
            elif action == "submit":
                if cmd.requester not in people or people.get(cmd.approver, {}).get("approval") != "yes":
                    raise InvalidChange("Выберите инициатора и согласующего из реестра проекта.")
                revision = repo.requirements(db, pid).get(cmd.requirement)
                if cmd.requirement is not None and revision is None:
                    raise InvalidChange("Укажите утверждённое требование проекта.")
                repo.submit(db, pid, dict(values, revision=revision, baseline=repo.baseline(db, pid)))
            elif action == "contact":
                if cmd.stakeholder not in people or not repo.request_exists(db, pid, cmd.request_id):
                    raise InvalidChange("Проверьте запрос и участника проекта.")
                repo.contact(db, pid, values)
            else:
                request = repo.pending(db, pid, cmd.request_id)
                if not request:
                    raise InvalidChange("Запрос не найден в проекте или решение уже принято.")
                issue_id = None
                if cmd.outcome == "approved":
                    description = (f"CR-{cmd.request_id} · {request['scope']}\n"
                                   f"Причина: {request['reason']}\nВлияние: {request['impact']}")
                    issue_id = create_issue(db, pid, IssueCreate(title=request["title"], type="Task",
                                            priority="Medium", description=description)).id
                repo.decide(db, pid, dict(values, issue_id=issue_id, approver=request["approver"],
                                          baseline=repo.baseline(db, pid)))
            repo.advance_version(db, pid)
