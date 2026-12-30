import json
import re
from dataclasses import dataclass
from sqlite3 import Row
from typing import Literal

from pydantic import Field

from app.integrations.llm.provider import LLMRequest, LLMResult
from app.integrations.llm.service import LLMService, RequestConflict
from app.modules.company.service import calendar_date
from app.modules.projects import repository as projects, work
from app.modules.projects.schemas import Command
from app.modules.projects.service import NotFound, StaleVersion
from app.modules.simulation.scenarios import parse_scenario, unique_fields
from app.modules.simulation.service import context, instantiate_scenario

from . import repository as repo
from .meetings import lookup
from .service import session


FIRST_DAY = "2032-05-03"


class SuggestAction(Command):
    type: Literal["suggest_action_item"]
    summary: str = Field(min_length=1, max_length=500)
    owner: int = Field(ge=0, le=2**63-1)
    due: str


def owners(db, mid):
    return {0: "Вы", **{i: p["name"] for i, p in repo.roster(db, mid).items() if p["eligible"]}}


def closed_meeting(db, mid):
    meeting = lookup(db, mid)
    if meeting["state"] != "closed" or meeting["day"] > projects.virtual_date(db):
        raise StaleVersion
    return meeting


def decode(kind, raw):
    try:
        if kind == "scenario_v1":
            scenario = parse_scenario(raw.encode())
            roles = [person.role for person in scenario.team]
            # A developer cannot review their own work. QA uses a separate pool.
            if (len({p.name.casefold() for p in scenario.team}) != len(scenario.team)
                    or not any(role in work.DEVELOPERS for role in roles)
                    or sum(role in work.STAGES["code_review"][3] for role in roles) < 2
                    or not any(role in work.STAGES["qa"][3] for role in roles)
                    or all(issue.type == "Epic" for issue in scenario.backlog)):
                raise ValueError
            return scenario
        data = json.loads(raw, object_pairs_hook=unique_fields)
        item = SuggestAction.model_validate(data, strict=True)
        calendar_date(item.due)
        return item
    except RecursionError as exc:
        raise ValueError from exc


def validate(db, mid, content, raw):
    if mid is None:
        if content.start_day != (projects.virtual_date(db) or FIRST_DAY):
            raise ValueError
        state = context(db, content, raw)
        if state["existing"]:
            raise StaleVersion
        return state
    meeting = closed_meeting(db, mid)
    people = owners(db, mid)
    if content.owner not in people or content.due < projects.virtual_date(db):
        raise ValueError
    return dict(meeting=meeting, owner=people[content.owner], item=content)


def unchanged(db, proposal):
    state = repo.proposal_state(db, proposal["meeting_id"])
    return all(proposal[key] == value for key, value in state.items())


@dataclass(frozen=True)
class ProposalService:
    llm: LLMService

    def history(self, mid):
        with session(self.llm.path, version=26) as db:
            db.row_factory = Row
            meeting = closed_meeting(db, mid) if mid else None
            return dict(meeting=meeting, history=repo.proposal_history(db, mid))

    def generate(self, rid, brief, mid=None):
        if not re.fullmatch(r"[a-f0-9]{32}", rid):
            raise ValueError
        brief = brief.strip()
        if (mid is None and not 1 <= len(brief) <= 1000) or (mid is not None and brief):
            raise ValueError
        with session(self.llm.path, version=26, write=True) as db:
            db.row_factory = Row
            # The request needs a workspace FK, but only approval sets the first virtual date.
            if mid is None:
                projects.initialize_workspace(db, None)
                kind = "scenario_v1"
                facts = (projects.virtual_date(db) or FIRST_DAY,)
            else:
                meeting = closed_meeting(db, mid)
                kind = "suggest_action_item"
                facts = (projects.virtual_date(db), meeting["title"], meeting["minutes_text"][:2000],
                         meeting["decisions"][:1000] or "Нет решений",
                         json.dumps(owners(db, mid), ensure_ascii=False))
            state = repo.proposal_state(db, mid)
            request = LLMRequest(request_id=rid, purpose=f"{kind}/{mid or 0}", role="PM",
                                 response_schema=kind, visible_context=facts, summary=brief,
                                 proposal_state=state)
        try:
            result = self.llm.generate(request)
        except RequestConflict as exc:
            raise StaleVersion from exc
        if result.status != "succeeded":
            raise ValueError
        content = decode(kind, result.text)
        with session(self.llm.path, version=26, write=True) as db:
            db.row_factory = Row
            if repo.proposal(db, rid):
                return
            if state != repo.proposal_state(db, mid):
                raise StaleVersion
            validate(db, mid, content, result.text)
            repo.save_proposal(db, rid, kind, mid, state)

    def preview(self, rid):
        with session(self.llm.path, version=26) as db:
            db.row_factory = Row
            row = repo.proposal(db, rid)
            if not row:
                raise NotFound
            view = dict(proposal=row, stale=False)
            if row["status"] == "pending":
                raw = LLMResult.model_validate_json(row["result_json"]).text
                try:
                    if not unchanged(db, row):
                        raise StaleVersion
                    view.update(validate(db, row["meeting_id"], decode(row["kind"], raw), raw))
                except (ValueError, StaleVersion):
                    view["stale"] = True
            return view

    def decide(self, rid, action):
        if action not in ("approve", "reject"):
            raise NotFound
        status = "approved" if action == "approve" else "rejected"
        with session(self.llm.path, version=26, write=True) as db:
            db.row_factory = Row
            row = repo.proposal(db, rid)
            if not row:
                raise NotFound
            if row["status"] == status:
                return
            if row["status"] != "pending":
                raise StaleVersion
            mid = row["meeting_id"]
            pid = lookup(db, mid)["project_id"] if mid else None
            evidence = dict(request_id=rid, kind=row["kind"], meeting_id=mid)
            if action == "approve":
                if not unchanged(db, row):
                    raise StaleVersion
                raw = LLMResult.model_validate_json(row["result_json"]).text
                content = decode(row["kind"], raw)
                state = validate(db, mid, content, raw)
                if mid is None:
                    pid = instantiate_scenario(db, content, raw, state["preview"])
                else:
                    meeting = state["meeting"]
                    item = repo.propose(db, mid, content)
                    if not repo.transition(db, mid, item, "proposed", "confirmed"):
                        raise StaleVersion
                    repo.revise(db, mid, "closed", meeting["minutes_text"], meeting["decisions"])
                    evidence.update(item=item, **content.model_dump())
            # Before the first project there is no virtual date. The decision row is the audit.
            event = projects.audit(db, pid, "proposal." + status, evidence) if projects.virtual_date(db) else None
            repo.record_decision(db, rid, status, event)
