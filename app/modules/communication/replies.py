import json
from dataclasses import dataclass
from sqlite3 import Row

from app.integrations.llm.provider import MAX_BYTES, LLMRequest
from app.integrations.llm.service import LLMService, RequestConflict
from app.modules.projects import repository as projects
from app.modules.projects.service import NotFound, StaleVersion

from . import repository as repo
from .service import session


def build_request(db, request_id, person, speaker, rows):
    facts = [f'Твой профиль · {person["name"]} · {person["seniority"]} · {person["persona"]}',
             f'Проект {person["key"]} · {person["project_name"][:160]}',
             f'Сегодня {rows[0]["virtual_date"]}']
    if person["title"]:
        facts.append(f'Встреча {person["title"]} · {person["agenda"][:600]}')
    roster = repo.roster(db, rows[0]["conversation_id"])
    if not any(p["role"] in ("Customer", "Stakeholder", "Mentor") for p in roster.values()):
        for task in repo.own_tasks(db, person["project"], speaker, rows[0]["virtual_date"]):
            facts.append(f'{person["key"]}-{task["number"]} · {task["title"][:120]} · '
                         f'{task["stage"]}, осталось {task["remaining"]} мин')
    names = {p["id"]: p["name"] for p in roster.values()}
    names[0] = "PM"

    def excerpt(row, limit):
        author = names[row["speaker"]]
        text = f'{author} · {row["body"]}'
        return text if len(text) <= limit else text[:limit-1] + "…"

    summary = "\n".join(excerpt(row, 100) for row in reversed(rows[8:]))
    base = LLMRequest(request_id=request_id, role=person["role"], visible_context=tuple(facts),
                      purpose="meeting" if person["title"] else "reply", summary=summary)
    remaining = MAX_BYTES - len(base.model_dump_json().encode())
    tail = []
    # The current round contains the PM question and at most two prior replies.
    for i, row in enumerate(rows[:8]):
        text = excerpt(row, 4000 if i == 0 else 600)
        budget = remaining // max(1, 3 - i)
        size = len(json.dumps(text, ensure_ascii=False).encode()) + 1
        if size > budget:
            if i >= 3:
                break
            # A JSON escape takes at most six bytes per character, plus quotes and comma.
            text = excerpt(row, (budget - 3) // 6)
            size = len(json.dumps(text, ensure_ascii=False).encode()) + 1
        tail.append(text)
        remaining -= size
    return LLMRequest(**(base.model_dump() | {"transcript_tail": tuple(reversed(tail))}))


@dataclass(frozen=True)
class Turn:
    source: str
    speaker: int
    request_id: str
    project: int
    meeting: bool
    name: str


@dataclass(frozen=True)
class ReplyService:
    llm: LLMService

    def _next(self, db, cid):
        db.row_factory = Row
        day = projects.virtual_date(db)
        rows = repo.recent(db, cid, day)
        index = next((i for i, row in enumerate(rows[:4]) if not row["speaker"]), None)
        if index is None or rows[index]["virtual_date"] != day:
            return None, None, None
        source = rows[index]
        plan = json.loads(source["payload"]).get("replies")
        if not plan or plan["provider"] != self.llm.provider.name or index >= len(plan["turns"]):
            return None, None, None
        delivered = [[row["speaker"], row["command_id"]] for row in reversed(rows[:index])]
        if delivered != plan["turns"][:index]:
            return None, None, None
        speaker, request_id = plan["turns"][index]
        person = repo.character(db, cid, speaker)
        if not person or not repo.active(db, person["project"], speaker):
            return None, None, None
        meeting = person["dm_employee_id"] is None
        if meeting and (person["state"] != "open" or person["day"] != day):
            return None, None, None
        if not meeting and speaker != person["dm_employee_id"]:
            return None, None, None
        turn = Turn(source["command_id"], speaker, request_id, person["project"], meeting, person["name"])
        request = build_request(db, request_id, person, speaker, rows)
        saved = repo.reply_status(db, request_id)
        # A retry reuses the original snapshot, even for an already generated answer.
        # Recheck it under the delivery write lock as well as before calling the provider.
        if saved and saved["request_json"] != request.model_dump_json():
            return None, None, None
        return turn, request, saved

    def status(self, cid):
        if not cid:
            return None
        with session(self.llm.path) as db:
            if not repo.available(db, 25):
                return None
            turn, _, row = self._next(db, cid)
            if turn:
                state, attempt = (row["status"], row["attempt"]) if row else ("waiting", 0)
                return dict(name=turn.name, request_id=turn.request_id, state=state, attempt=attempt,
                            meeting=turn.meeting)

    def retry(self, cid, data, *, meeting):
        if not cid or data.keys() != {"request_id", "attempt"}:
            raise ValueError
        status = self.status(cid)
        if status and status["meeting"] != meeting:
            raise NotFound
        if not status or (data["request_id"], data["attempt"]) != (status["request_id"], str(status["attempt"])):
            raise StaleVersion
        self.run(cid, retry=status)

    def run(self, cid, source=None, retry=None):
        if not cid:
            return
        for _ in range(3):
            with session(self.llm.path, version=25) as db:
                turn, request, _ = self._next(db, cid)
            if not turn or (source and turn.source != source):
                return
            source = turn.source
            try:
                if retry and retry["request_id"] != turn.request_id:
                    raise StaleVersion
                if retry and retry["attempt"]:
                    result = self.llm.retry(turn.request_id, retry["attempt"])
                else:
                    result = self.llm.generate(request)
                retry = None
            except RequestConflict:
                return
            if result.status != "succeeded":
                return
            with session(self.llm.path, version=25, write=True) as db:
                current, _, _ = self._next(db, cid)
                if current != turn:
                    return
                repo.append(db, turn.project, cid, turn.speaker, result.text, turn.request_id)
                if turn.meeting:
                    repo.revise(db, cid, "open", "", "")
