from pydantic import Field, field_validator

from app.modules.projects.schemas import Versioned


class PackageCommand(Versioned):
    @field_validator("*", mode="before")
    @classmethod
    def whole_numbers(cls, value, info):
        if info.field_name in ("title", "reference"):
            return value
        if info.field_name == "parent_id" and value in ("", None):
            return None
        return cls.positive_integer(value)


class Add(PackageCommand):
    title: str = Field(min_length=1, max_length=200)
    parent_id: int | None = Field(gt=0, le=2**63 - 1)


class Target(PackageCommand):
    node_id: int = Field(gt=0, le=2**63 - 1)


class Move(Target):
    parent_id: int | None = Field(gt=0, le=2**63 - 1)


class Link(Target):
    issue_id: int = Field(gt=0, le=2**63 - 1)


class Expert(Target):
    minutes: int = Field(ge=0, le=2**63 - 1)


class Analog(Expert):
    reference: str = Field(min_length=1, max_length=200)
    percent: int = Field(gt=0, le=2**63 - 1)


class Pert(Target):
    optimistic: int = Field(ge=0, le=2**63 - 1)
    likely: int = Field(ge=0, le=2**63 - 1)
    pessimistic: int = Field(ge=0, le=2**63 - 1)
