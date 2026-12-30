import re
from typing import Literal, get_args

from pydantic import Field, field_validator

from app.modules.projects.schemas import Command, Versioned

Role = Literal["CEO", "CTO", "Head PM", "Mentor", "PO", "Product Manager", "SM", "BA", "SA",
               "Tech Lead", "BE", "FE", "QA", "QA Lead", "UX", "DevOps", "Customer", "Stakeholder"]
ROLES = get_args(Role)


def rubles(kopecks):
    return f"{kopecks // 100},{kopecks % 100:02d}"


def parse_kopecks(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,17}([.,][0-9]{1,2})?", value):
        raise ValueError("Invalid RUB amount")
    whole, _, fraction = value.replace(",", ".").partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))


class Company(Versioned):
    name: str = Field(min_length=1, max_length=120)


class Member(Versioned):
    employee_id: int = Field(gt=0, le=2**63 - 1)

    @field_validator("employee_id", mode="before")
    @classmethod
    def identifier(cls, value):
        return cls.positive_integer(value)


class ProfileFields(Command):
    name: str = Field(min_length=1, max_length=120)
    role: Role
    seniority: str = Field(min_length=1, max_length=60)
    persona: str = Field(default="", max_length=1000)
    skills: str = Field(default="", max_length=500)
    rate_kopecks: int = Field(alias="rate", ge=0, le=2**63 - 1)
    productivity: int = Field(ge=60, le=140)
    morale: int = Field(ge=0, le=100)
    fatigue: int = Field(ge=50, le=100)

    @field_validator("productivity", "morale", "fatigue", mode="before")
    @classmethod
    def percent(cls, value):
        return Versioned.positive_integer(value)

    @field_validator("rate_kopecks", mode="before")
    @classmethod
    def hourly(cls, value):
        return parse_kopecks(value)

    @field_validator("skills")
    @classmethod
    def competencies(cls, value):
        items = dict.fromkeys(s.strip() for s in value.split(",") if s.strip())
        result = ", ".join(items)
        if any(len(s) > 80 for s in items) or len(result) > 500:
            raise ValueError("Invalid skills")
        return result


class Profile(ProfileFields, Versioned):
    pass


class Edit(Profile, Member):
    pass


class Minutes(Versioned):
    minutes: int = Field(ge=0, le=1440)

    @field_validator("minutes", mode="before")
    @classmethod
    def whole(cls, value):
        return cls.positive_integer(value)


class Meeting(Minutes):
    start: str = Field(pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")


class Absence(Minutes):
    until: str = Field(default="", pattern=r"^(?:[0-9]{4}-[0-9]{2}-[0-9]{2})?$")
