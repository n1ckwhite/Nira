from hashlib import sha256
from typing import Literal

from pydantic import Field, model_validator

from app.modules.projects.schemas import Command


class Rule(Command):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,48}$")
    type: Literal["scenario", "random", "decision"]
    phase: Literal["before_work", "after_work"]
    offset: int = Field(default=0, ge=0, le=36500)
    probability: int = Field(default=100, ge=0, le=100)
    cooldown: int = Field(default=0, ge=0, le=36500)
    source: str | None = None
    answer: Literal["accept", "decline"] | None = None
    visibility: Literal["visible", "hidden"] = "visible"
    message: str = Field(min_length=1, max_length=200)
    effect: Literal["notification", "blocker", "demand", "defect"] = "notification"
    issue: int | None = Field(default=None, ge=1)
    resolution: Literal["auto", "choice", "ack", "unblock"] = "auto"

    @model_validator(mode="after")
    def consistent(self):
        if self.type != "random" and (self.probability != 100 or self.cooldown):
            raise ValueError("Only random rules use probability and cooldown")
        if self.type == "decision":
            if not self.source or not self.answer or self.offset:
                raise ValueError("Decision requires a source and answer")
        elif self.source is not None or self.answer is not None:
            raise ValueError("Unexpected decision fields")
        if self.effect == "blocker":
            if not self.issue or self.resolution != "unblock":
                raise ValueError("Blocker needs an issue and unblock resolution")
        elif self.issue is not None or self.resolution == "unblock":
            raise ValueError("Unexpected blocker fields")
        if self.visibility == "hidden" and (self.resolution != "auto" or self.effect != "notification"):
            raise ValueError("Hidden rules cannot require user action or expose their message")
        if self.resolution == "choice" and (self.type != "scenario" or self.effect != "notification"):
            raise ValueError("Choice requires a one-off prompt")
        return self


def draw(seed, day, rule_id, occurrence):
    key = f"{seed}:{day}:{rule_id}:{occurrence}".encode("ascii")
    return int.from_bytes(sha256(key).digest(), "big") % 100
