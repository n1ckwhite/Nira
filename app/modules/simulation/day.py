from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.modules.company.capacity import default_minutes


class Advance(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    workspace_id: int = Field(gt=0, le=2**63 - 1)
    expected_day: date
    command_id: str = Field(pattern=r"^[a-zA-Z0-9._:-]{1,128}$")


@dataclass(frozen=True)
class DayResult:
    run_id: int
    workspace_id: int
    command_id: str
    from_day: str
    to_day: str
    state_version: int
    rules_version: int
    event_id: int


def next_workday(day, overrides):
    for ordinal in range(day.toordinal() + 1, date.max.toordinal() + 1):
        candidate = date.fromordinal(ordinal)
        if overrides.get(candidate.isoformat(), default_minutes(candidate)):
            return candidate.isoformat()
    raise ValueError("Нет следующей рабочей даты.")
