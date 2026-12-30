import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Methodology = Literal["Scrum", "Kanban", "Scrumban", "Waterfall", "Hybrid"]
IssueType = Literal["Task", "Epic", "Story", "Subtask", "Bug", "Spike"]
Priority = Literal["Medium", "High", "Low"]


class Command(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", frozen=True)

    @field_validator("*")
    @classmethod
    def reject_null(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Invalid character")
        return value


class ProjectCreate(Command):
    key: str = Field(pattern=r"^[A-Z][A-Z0-9]{0,15}$")
    name: str = Field(min_length=1, max_length=120)
    methodology: Methodology
    goal: str = Field(default="", max_length=2000)

    @field_validator("key", mode="before")
    @classmethod
    def normalize(cls, value: str) -> str:
        return value.upper() if isinstance(value, str) and value.isascii() else value


class IssueCreate(Command):
    title: str = Field(min_length=1, max_length=200)
    type: IssueType
    priority: Priority
    description: str = Field(default="", max_length=5000)


class Versioned(Command):
    expected_version: int = Field(gt=0, le=2**63 - 1)

    @field_validator("expected_version", "ready", "accepted", mode="before", check_fields=False)
    @classmethod
    def positive_integer(cls, value):
        if type(value) is int or (isinstance(value, str) and value.isascii() and value.isdecimal()):
            return value
        raise ValueError("Invalid version")


class IssueMove(Versioned):
    accepted: int | None = Field(default=None, gt=0, le=2**63 - 1)
    target: str = Field(min_length=1, max_length=100)
    reason: str = Field(default="", max_length=500)


class BoardMove(IssueMove):
    rank: int | None = Field(default=None, gt=0, le=2**63 - 1)

    @field_validator("rank", mode="before")
    @classmethod
    def positive_rank(cls, value):
        return cls.positive_integer(value)


class BacklogEdit(Versioned):
    rank: int = Field(gt=0, le=2**63 - 1)
    priority: Priority
    epic_id: int | None = Field(gt=0, le=2**63 - 1)
    sp: int | None = Field(ge=0, le=2**63 - 1)
    planned_minutes: int | None = Field(alias="hours", ge=0, le=2**63 - 1)

    @field_validator("epic_id", "sp", "rank", mode="before")
    @classmethod
    def optional_number(cls, value):
        if value in ("", None):
            return None
        if type(value) is int or (isinstance(value, str) and value.isascii() and value.isdecimal()):
            return value
        raise ValueError("Invalid number")

    @field_validator("planned_minutes", mode="before")
    @classmethod
    def parse_hours(cls, value):
        if value in ("", None):
            return None
        match = re.fullmatch(r"([0-9]{1,18})(?::([0-5][0-9])|[.,]([0-9]{1,2}))?", str(value))
        if not match:
            raise ValueError("Invalid hours")
        hours, minutes, fraction = match.groups()
        hundredths = int((fraction or "0").ljust(2, "0"))
        if hundredths * 60 % 100:
            raise ValueError("Use whole minutes")
        return int(hours) * 60 + int(minutes or 0) + hundredths * 60 // 100


class WipLimit(Versioned):
    limit: int | None = Field(gt=0, le=2**63 - 1)

    @field_validator("limit", mode="before")
    @classmethod
    def optional_limit(cls, value):
        if value in ("", None):
            return None
        if type(value) is int or (isinstance(value, str) and value.isascii() and value.isdecimal()):
            return value
        raise ValueError("Invalid limit")


ServiceClass = Literal["Standard", "Expedite", "Fixed Date", "Intangible"]


class IssueDetails(Versioned):
    service_class: ServiceClass = "Standard"
    assignee: Literal["user"] | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(max_length=5000)
    priority: Priority
    acceptance_criteria: str = Field(max_length=3000)
    labels: str = Field(max_length=500)
    start_date: str | None
    due_date: str | None
    parent_id: int | None = Field(gt=0, le=2**63 - 1)
    predecessors: str = Field(max_length=1000)

    @field_validator("assignee", mode="before")
    @classmethod
    def optional_assignee(cls, value):
        return None if value == "" else value

    @field_validator("parent_id", mode="before")
    @classmethod
    def parent(cls, value):
        return None if value in ("", None) else cls.positive_integer(value)

    @field_validator("start_date", "due_date")
    @classmethod
    def calendar_day(cls, value):
        if not value:
            return None
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("Invalid date")
        return value

    @field_validator("labels")
    @classmethod
    def unique_labels(cls, value):
        labels = ", ".join(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))
        if len(labels) > 500:
            raise ValueError("Too many labels")
        return labels

    @field_validator("predecessors")
    @classmethod
    def issue_numbers(cls, value):
        if not value:
            return ""
        parts = [part.strip() for part in value.split(",")]
        if not all(re.fullmatch(r"[1-9][0-9]{0,18}", part) for part in parts):
            raise ValueError("Invalid issue numbers")
        numbers = ", ".join(sorted(set(parts), key=int))
        if len(numbers) > 1000:
            raise ValueError("Too many predecessors")
        return numbers


class IssueComment(Command):
    command_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    message: str = Field(min_length=1, max_length=4000)


class SprintPlan(Command):
    goal: str = Field(min_length=1, max_length=500)
    start_date: date
    end_date: date

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def calendar_day(cls, value):
        if isinstance(value, str) and not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Invalid date")
        return value


class SprintMember(Versioned):
    ready: int | None = Field(default=None, gt=0, le=2**63 - 1)
    number: int = Field(gt=0, le=2**63 - 1)
    issue_version: int = Field(gt=0, le=2**63 - 1)

    @field_validator("number", "issue_version", mode="before")
    @classmethod
    def positive(cls, value):
        return cls.positive_integer(value)


class ScrumRules(Versioned):
    product_goal: str = Field(min_length=1, max_length=2000)
    dor: str = Field(default="", max_length=2000)
    dod: str = Field(min_length=1, max_length=2000)


CARDS = (0, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89)


class PokerCard(Versioned):
    revision: int = Field(ge=0, le=2**63 - 1)
    card: int
    seats: int | None = Field(default=None, ge=2, le=12)

    @field_validator("revision", "card", "seats", mode="before")
    @classmethod
    def integer(cls, value):
        return cls.positive_integer(value)

    @field_validator("card")
    @classmethod
    def valid_card(cls, value):
        if value not in CARDS:
            raise ValueError("Invalid card")
        return value


class PhaseDeadline(Versioned):
    due: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

    @field_validator("due")
    @classmethod
    def calendar_day(cls, value):
        date.fromisoformat(value)
        return value


class PhaseDraft(PhaseDeadline):
    name: str = Field(min_length=1, max_length=120)
    milestone: str = Field(min_length=1, max_length=200)
    criteria: str = Field(min_length=1, max_length=1000)


class PhaseTarget(Versioned):
    position: int = Field(gt=0, le=2**63 - 1)

    @field_validator("position", mode="before")
    @classmethod
    def phase_number(cls, value):
        return cls.positive_integer(value)


class PhaseGate(PhaseTarget):
    evidence: str = Field(min_length=1, max_length=1000)


class PhaseChange(PhaseTarget, PhaseDeadline):
    reason: str = Field(min_length=1, max_length=1000)


class SmartGoal(Versioned):
    specific: str = Field(min_length=1, max_length=2000)
    measurable: str = Field(min_length=1, max_length=500)
    achievable: str = Field(min_length=1, max_length=500)
    relevant: str = Field(min_length=1, max_length=500)
    due: date

    @field_validator("due", mode="before")
    @classmethod
    def calendar_date(cls, value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Expected ISO date")
        return value


RequirementKind = Literal["ФТ", "НФТ", "Бизнес", "User Story"]


class RequirementDraft(Versioned):
    kind: RequirementKind
    statement: str = Field(min_length=1, max_length=2000)
    criteria: str = Field(min_length=1, max_length=2000)
    links: str = Field(default="", max_length=1000)


class RequirementTarget(Versioned):
    number: int = Field(gt=0, le=2**63 - 1)

    @field_validator("number", mode="before")
    @classmethod
    def validate_number(cls, value):
        return cls.positive_integer(value)


class RequirementRevision(RequirementDraft, RequirementTarget):
    pass


class WorkPlan(Versioned):
    developer: int = Field(gt=0, le=2**63 - 1)
    reviewer: int = Field(gt=0, le=2**63 - 1)
    tester: int = Field(gt=0, le=2**63 - 1)
    development: int = Field(gt=0, le=2**63 - 1)
    review: int = Field(gt=0, le=2**63 - 1)
    qa: int = Field(gt=0, le=2**63 - 1)
    context: int = Field(ge=70, le=100, default=100)
