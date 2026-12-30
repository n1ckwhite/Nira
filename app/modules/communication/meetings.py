import re
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Row

from pydantic import Field, field_validator

from app.modules.company import repository as calendar
from app.modules.company.schemas import Meeting
from app.modules.company.service import calendar_date, reserve_meeting
from app.modules.projects import repository as projects
from app.modules.projects.schemas import Versioned
from app.modules.projects.service import NotFound, StaleVersion

from . import repository as repo
from .service import Message, reply_plan, session


class Plan(Meeting):
    title: str = Field(min_length=1, max_length=160)
    agenda: str = Field(min_length=1, max_length=4000)
    day: str
    minutes: int = Field(gt=0, le=1440)


class Record(Versioned):
    minutes_text: str = Field(min_length=1, max_length=4000)
    decisions: str = Field(default="", max_length=2000)


class Action(Versioned):
    summary: str = Field(min_length=1, max_length=500)
    owner: int = Field(ge=0, le=2**63 - 1)
    due: str

    @field_validator("owner", mode="before")
    @classmethod
    def validate_owner(cls, value):
        return cls.positive_integer(value)


class Review(Versioned):
    item: int = Field(gt=0, le=2**63 - 1)

    @field_validator("item", mode="before")
    @classmethod
    def validate_item(cls, value):
        return cls.positive_integer(value)


TRANSITIONS = {"confirm": ("proposed", "confirmed"), "reject": ("proposed", "rejected"),
               "done": ("confirmed", "done")}
COMMANDS = {"close": Record, "edit": Record, "cancel": Versioned, "add": Action,
            **dict.fromkeys(TRANSITIONS, Review)}


def select_speakers(db, meeting, body, recipient):
    people = [p for p in repo.roster(db, meeting["id"]).values() if p["eligible"]]
    if recipient is not None:
        if type(recipient) is not int or not any(p["id"] == recipient for p in people):
            raise ValueError
        return [recipient]
    if not people:
        raise ValueError
    text = body.casefold()
    words = set(re.findall(r"\w+", text))

    def priority(person):
        role = person["role"].casefold()
        return (person["name"].casefold() not in text, words.isdisjoint(role.split()), person["id"])

    return [p["id"] for p in sorted(people, key=priority)[:3]]


def lookup(db, mid):
    rows = repo.meetings(db, mid)
    if not rows:
        raise NotFound
    return rows[0]


@dataclass(frozen=True)
class MeetingService:
    path: Path

    @contextmanager
    def _session(self, write=False):
        with session(self.path, write=write, version=24) as db:
            db.row_factory = Row
            yield db

    def page(self, mid=None, pid=None):
        with self._session() as db:
            day = projects.virtual_date(db)
            people = repo.contacts(db)
            choices = {p["project"]: p["key"] for p in people}
            if pid is not None and pid not in choices:
                raise NotFound
            schedule = repo.meetings(db)
            current = next((m for m in schedule if m["id"] == mid), None)
            if mid is not None and not current:
                raise NotFound
            return dict(virtual_date=day, meetings=schedule, meeting=current,
                        choices=choices, pid=pid, contacts=[p for p in people if p["project"] == pid],
                        company_version=calendar.company(db, projects.WORKSPACE)["version"],
                        roster=repo.roster(db, mid) if mid else {},
                        messages=repo.transcript(db, mid, day) if mid else [],
                        items=repo.actions(db, mid) if mid else [])

    def create(self, pid, members, data):
        plan = Plan.model_validate(data)
        start = int(plan.start[:2]) * 60 + int(plan.start[3:])
        calendar_date(plan.day)
        if start + plan.minutes > 1440:
            raise ValueError
        if not members or len(set(members)) != len(members):
            raise ValueError
        with self._session(write=True) as db:
            if not all(type(eid) is int and 0 < eid <= 2**63 - 1 and repo.active(db, pid, eid) for eid in members):
                raise ValueError
            mid = repo.create_meeting(db, pid, members, plan, start)
            reserve_meeting(db, mid, pid, members, plan.day, start, plan.minutes, plan.expected_version)
            projects.audit(db, pid, "meeting.created", dict(meeting_id=mid, members=members, **plan.model_dump()))
            return mid

    def send(self, mid, data, *, provider=None, recipient=None):
        return self._append(mid, 0, Message.model_validate(data), provider, recipient)

    def receive(self, mid, speaker, body, command_id):
        if type(speaker) is not int or speaker <= 0:
            raise NotFound
        self._append(mid, speaker, Message(body=body, command_id=command_id))

    def _append(self, mid, speaker, message, provider=None, recipient=None):
        with self._session(write=True) as db:
            m = lookup(db, mid)
            if speaker and speaker not in repo.roster(db, mid):
                raise NotFound
            previous = repo.previous(db, message.command_id)
            if previous:
                if (tuple(previous) != (mid, speaker, message.body) or
                        repo.previous_recipient(db, message.command_id) != recipient):
                    raise StaleVersion
                return
            if m["state"] != "open" or m["day"] != projects.virtual_date(db):
                raise StaleVersion
            replies = None
            if provider:
                if not repo.available(db, 25):
                    raise NotFound
                speakers = select_speakers(db, m, message.body, recipient)
                replies = reply_plan(provider, speakers, recipient)
            repo.append(db, m["project_id"], mid, speaker, message.body, message.command_id, replies=replies)
            repo.revise(db, mid, "open", "", "")
            return mid

    def update(self, mid, action, data):
        if action not in COMMANDS:
            raise NotFound
        command = COMMANDS[action].model_validate(data)
        with self._session(write=True) as db:
            m = lookup(db, mid)
            day = projects.virtual_date(db)
            if command.expected_version != m["version"] or m["state"] == "cancelled":
                raise StaleVersion
            payload = command.model_dump()
            if action == "cancel":
                if m["day"] < day or m["version"] != 1:
                    raise StaleVersion
                calendar.release_meeting(db, projects.WORKSPACE, mid)
                m["state"] = "cancelled"
            elif m["day"] > day or (m["state"] == "open" and action != "close"):
                raise StaleVersion
            elif action in ("close", "edit"):
                if action == "close" and m["state"] != "open":
                    raise StaleVersion
                m.update(state="closed", minutes_text=command.minutes_text, decisions=command.decisions)
            elif action == "add":
                calendar_date(command.due)
                if command.due < day or (command.owner and command.owner not in repo.roster(db, mid)):
                    raise ValueError
                payload["item"] = repo.propose(db, mid, command)
            elif not repo.transition(db, mid, command.item, *TRANSITIONS[action]):
                raise StaleVersion
            repo.revise(db, mid, m["state"], m["minutes_text"], m["decisions"])
            projects.audit(db, m["project_id"], "meeting." + action, dict(meeting_id=mid, **payload))
