import json
from datetime import date

from pydantic import Field, field_validator, model_validator

from app.modules.company.schemas import ProfileFields
from app.modules.projects.schemas import Command, IssueCreate, ProjectCreate

from .rules import Rule


class Scenario(Command):
    schema_version: int = Field(strict=True, ge=1, le=1)
    seed: int = Field(strict=True, ge=0, le=2**63 - 1)
    start_day: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    company: str = Field(min_length=1, max_length=120)
    project: ProjectCreate
    team: list[ProfileFields] = Field(min_length=1, max_length=30)
    backlog: list[IssueCreate] = Field(min_length=1, max_length=100)
    rules: list[Rule] = Field(default_factory=list, max_length=64)

    @model_validator(mode="after")
    def check_rules(self):
        rules = {rule.id: rule for rule in self.rules}
        if len(rules) != len(self.rules):
            raise ValueError("Duplicate rule id")
        for rule in self.rules:
            if rule.issue and rule.issue > len(self.backlog):
                raise ValueError("Unknown task")
            if rule.source and (rule.source not in rules or rules[rule.source].resolution != "choice"):
                raise ValueError("Unknown decision")
        return self

    @field_validator("start_day")
    @classmethod
    def valid_day(cls, value):
        return date.fromisoformat(value).isoformat()


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate field")
        result[key] = value
    return result


def parse_scenario(raw: bytes) -> Scenario:
    if len(raw) > 65536:
        raise ValueError("Scenario too large")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    return Scenario.model_validate(data, strict=True)
