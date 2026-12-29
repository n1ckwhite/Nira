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


class IssueMove(Command):
    target: str = Field(min_length=1, max_length=100)
    expected_version: int = Field(gt=0, le=2**63 - 1)
    reason: str = Field(default="", max_length=500)

    @field_validator("expected_version", mode="before")
    @classmethod
    def positive_integer(cls, value):
        if type(value) is int or (isinstance(value, str) and value.isascii() and value.isdecimal()):
            return value
        raise ValueError("Invalid version")
