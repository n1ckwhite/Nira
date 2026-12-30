from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from secrets import token_hex
from sqlite3 import Row

from pydantic import BaseModel, Field, field_validator

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.projects import repository as projects
from app.modules.projects.service import NotFound, StaleVersion

from . import repository as repo


INBOX_FILTERS = ("all", "unread", "system")


class Message(BaseModel, extra="forbid"):
    body: str
    command_id: str = Field(pattern=r"^[0-9a-f]{32}$")

    @field_validator("body")
    @classmethod
    def clean_body(cls, value):
        if not 1 <= len(value.strip()) <= 4000 or "\0" in value:
            raise ValueError
        return value.strip()


def reply_plan(provider, speakers, recipient=None):
    if provider:
        return dict(provider=provider, recipient=recipient,
                    turns=[[speaker, token_hex(16)] for speaker in speakers])


def find_contact(rows, project, employee):
    return next((r for r in rows if (r["project"], r["employee"]) == (project, employee)), None)


@contextmanager
def session(path, *, write=False, version=23):
    if not path.is_file():
        raise NotFound
    with (unit_of_work if write else connect)(path) as db:
        if not write:
            db.execute("BEGIN")
        if not repo.available(db, version):
            raise NotFound
        yield db


@dataclass(frozen=True)
class ConversationService:
    path: Path

    def inbox(self, project=None, employee=None, event=None, filter_by="all"):
        if filter_by not in INBOX_FILTERS:
            raise NotFound
        with session(self.path) as db:
            db.row_factory = Row
            day = projects.virtual_date(db)
            people = repo.contacts(db)
            threads = repo.threads(db, day)
            notices = repo.notifications(db, day)
            contact = find_contact(people, project, employee)
            thread = find_contact(threads, project, employee)
            notice = next((n for n in notices if n["event_id"] == event), None)
            if (event and not notice) or (project and not (thread or contact)):
                raise NotFound
            messages = repo.transcript(db, thread["id"], day) if thread else []
        items = notices if filter_by == "system" else notices + threads
        if filter_by == "unread":
            items = [item for item in items if item["unread"]]
        items.sort(key=lambda i: i["event_id"], reverse=True)
        return dict(virtual_date=day, contacts=people, entries=items, filter_by=filter_by,
                    thread=thread or contact, can_send=bool(contact), messages=messages, notice=notice)

    def send(self, project, employee, body, command_id, *, provider=None):
        return self._append(project, employee, 0, body, command_id, provider)

    def receive(self, project, employee, speaker, body, command_id):
        if type(speaker) is not int or speaker <= 0 or speaker != employee:
            raise NotFound
        self._append(project, employee, speaker, body, command_id)

    def _append(self, project, employee, speaker, body, command_id, provider=None):
        message = Message(body=body, command_id=command_id)
        body = message.body
        with session(self.path, write=True) as db:
            current = repo.conversation(db, project, employee)
            previous = repo.previous(db, command_id)
            if previous:
                if not current or previous != (current[0], speaker, body):
                    raise StaleVersion
                return
            if not repo.active(db, project, employee):
                raise NotFound
            cid = current[0] if current else repo.create(db, project, employee)
            if provider and not repo.available(db, 25):
                raise NotFound
            repo.append(db, project, cid, speaker, body, command_id, replies=reply_plan(provider, [employee]))
            return cid

    def read(self, project, employee, through):
        with session(self.path, write=True) as db:
            current = repo.conversation(db, project, employee)
            if not current:
                raise NotFound
            cid, cursor = current
            if through <= cursor:
                return
            if not repo.mark_thread(db, cid, through, projects.virtual_date(db)):
                raise ValueError
            projects.audit(db, project, "conversation.read", dict(conversation_id=cid, through=through))

    def read_event(self, event):
        with session(self.path, write=True) as db:
            db.row_factory = Row
            notices = repo.notifications(db, projects.virtual_date(db))
            item = next((n for n in notices if n["event_id"] == event), None)
            if not item:
                raise NotFound
            if item["unread"]:
                audit = projects.audit(db, item["project"], "notification.read", dict(event_id=event))
                repo.mark_notification(db, event, audit)
