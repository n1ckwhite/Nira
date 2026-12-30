from dataclasses import dataclass
from datetime import date
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.simulation.repository import visible_events

from . import repository as repo, work
from .schemas import (
    WorkPlan,
    RequirementDraft, RequirementRevision, RequirementTarget, SmartGoal,
    BacklogEdit, BoardMove, IssueComment, IssueCreate, IssueDetails, IssueMove, PokerCard,
    PhaseChange, PhaseDraft, PhaseGate, PhaseTarget, ProjectCreate, ScrumRules, SprintMember, SprintPlan, Versioned, WipLimit,
)


class CommentConflict(Exception):
    pass


class MissingConfirmation(Exception):
    pass


class InvalidMove(Exception):
    pass


FLOW_METHODS = ("Kanban", "Scrumban")


class PullConflict(Exception):
    pass


def next_pull(issues: list[dict]) -> dict | None:
    ready = (row for row in issues if row["code"] == "todo" and not row["reason"])
    return min(ready, key=lambda row: (row["service_class"] != "Expedite", row["rank"]), default=None)


class WipFull(Exception):
    pass


class StaleVersion(Exception):
    pass


def confirm(rules: dict, field: str, version: int | None) -> None:
    if rules[field] and version is None:
        raise MissingConfirmation
    if version is not None and (not rules[field] or version != rules["version"]):
        raise StaleVersion


@dataclass(frozen=True)
class Moved:
    id: int
    version: int
    event_id: int


def available_moves(issue: dict, transitions: list[dict]) -> list[dict]:
    if issue["category"] == "cancelled":
        return []
    if issue["reason"]:
        return [{"code": "unblock", "name": "Снять блокировку"}] + [
            item for item in transitions if item["category"] == "cancelled"
        ]
    if issue["category"] == "done":
        return transitions
    return transitions + [{"code": "block", "name": "Заблокировать"}]


class DuplicateKey(Exception):
    pass


class NotFound(Exception):
    pass


@dataclass(frozen=True)
class Created:
    id: int
    event_id: int
    number: int | None = None
    version: int = 1


def create_project(db, data: ProjectCreate) -> Created:
    project_id = repo.insert_project(db, data)
    if project_id is None:
        raise DuplicateKey
    repo.copy_workflow(db, project_id)
    event = repo.audit(db, project_id, "project.created", data.model_dump() | {"state": "Draft"})
    return Created(project_id, event)


def create_issue(db, project_id: int, data: IssueCreate) -> Created:
    issue_id, number = repo.insert_issue(db, project_id, data)
    payload = data.model_dump() | {"number": number, "state": "backlog"}
    event = repo.audit(db, project_id, "issue.created", payload, issue_id)
    return Created(issue_id, event, number)


@dataclass
class ProjectService:
    path: Path

    def create(self, data: ProjectCreate) -> Created:
        with unit_of_work(self.path) as db:
            repo.initialize_workspace(db, date.today().isoformat())
            return create_project(db, data)

    def overview(self) -> dict:
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.row_factory = Row
            db.execute("BEGIN")
            return {"projects": repo.projects(db), "virtual_date": repo.virtual_date(db),
                    "events": visible_events(db, repo.WORKSPACE)}

    def detail(self, project_id: int, number: int | None = None, *, board: bool = False, listing: bool = False) -> dict:
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.row_factory = Row
            if listing or board or number is not None:
                db.execute("BEGIN")
            projects = repo.projects(db, project_id)
            if not projects:
                raise NotFound
            day = repo.virtual_date(db)
            if day is None:
                raise RuntimeError("Missing virtual date")
            issues = repo.issues(db, project_id, number)
            if number is not None and not issues:
                raise NotFound
            if number is not None:
                issue = issues[0]
                issue["work"] = work.details(db, issue)
                issue["moves"] = available_moves(issue, repo.transitions(db, issue["state_id"]))
                issue["predecessors"] = repo.predecessors(db, issue)
                issue["related"] = repo.related_issues(db, issue)
                issue["requirements"] = repo.linked_requirements(db, issue)
                issue["comments"] = repo.comments(db, issue, day)
                issue["history"] = repo.issue_history(db, issue["id"], day)
            result = {"project": projects[0], "issues": issues, "virtual_date": day}
            if (listing or board or number is not None) and projects[0]["methodology"] in ("Scrum", "Scrumban"):
                result["rules"] = repo.scrum_rules(db, project_id)
            result["flow"] = projects[0]["methodology"] in FLOW_METHODS
            if listing:
                work.show_assignees(db, project_id, issues)
                result["projects"] = repo.projects(db)
            if listing or board:
                result["lanes"] = repo.lanes(db, project_id)
            if board:
                lanes = result["lanes"]
                by_id = {lane["id"]: lane for lane in lanes}
                options = {}
                for lane in lanes:
                    lane["count"] = 0
                    lane["cards"] = []
                    options[lane["id"]] = repo.transitions(db, lane["id"])
                for issue in issues:
                    by_id[issue["state_id"]]["count"] += 1
                    issue["moves"] = available_moves(issue, options[issue["state_id"]])
                if result["flow"]:
                    result["pull"] = next_pull(issues)
                result["wip"] = sum(lane["count"] for lane in lanes if lane["category"] == "active")
            return result

    def change_limit(self, project_id: int, code: str, data: WipLimit) -> None:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            lanes = repo.lanes(db, project_id)
            if not lanes:
                raise NotFound
            lane = next((item for item in lanes if item["code"] == code), None)
            if lane is None or lane["category"] != "active":
                raise InvalidMove
            if lane["version"] != data.expected_version:
                raise StaleVersion
            if lane["wip_limit"] == data.limit:
                return
            if not repo.set_limit(db, lane, data.limit):
                raise StaleVersion
            repo.audit(db, project_id, "workflow.wip_changed", {
                "state": code, "from": lane["wip_limit"], "to": data.limit,
                "version": data.expected_version + 1,
            })


@dataclass
class IssueService:
    path: Path

    def create(self, project_id: int, data: IssueCreate) -> Created:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            if not repo.projects(db, project_id):
                raise NotFound
            return create_issue(db, project_id, data)

    def move(self, project_id: int, number: int, data: IssueMove) -> Moved | None:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            rows = repo.issues(db, project_id, number)
            if not rows:
                raise NotFound
            issue = rows[0]
            if issue["version"] != data.expected_version:
                raise StaleVersion
            requested_rank = data.rank if isinstance(data, BoardMove) else None
            rank = requested_rank if requested_rank is not None else issue["rank"]
            if requested_rank is not None and data.target == issue["code"]:
                if data.reason:
                    raise InvalidMove
                self._shift_ranks(db, project_id, issue, rank)
                return self._record_edit(db, project_id, issue, {"rank": rank})
            options = available_moves(issue, repo.transitions(db, issue["state_id"]))
            target = next((item for item in options if item["code"] == data.target), None)
            if target is None or bool(data.reason) != (data.target == "block"):
                raise InvalidMove
            if (issue["methodology"] in FLOW_METHODS and issue["code"] == "todo"
                    and data.target == "in_progress"):
                head = next_pull(repo.issues(db, project_id))
                if head and head["id"] != issue["id"]:
                    raise PullConflict(f"{issue['project_key']}-{head['number']}")
            if data.target == "in_progress" and issue["code"] in ("code_review", "qa", "done"):
                db.execute("UPDATE issue_stages SET remaining=effort WHERE issue_id=?", (issue["id"],))
            if data.target == "done":
                confirm(repo.scrum_rules(db, project_id), "dod", data.accepted)
            day = repo.virtual_date(db)
            if day is None:
                raise RuntimeError("Missing virtual date")
            state_id = target.get("id", issue["state_id"])
            limit = target.get("wip_limit")
            if limit is not None and repo.lane_count(db, project_id, state_id) >= limit:
                raise WipFull(target["name"], limit)
            if rank != issue["rank"] and "id" not in target:
                raise InvalidMove
            self._shift_ranks(db, project_id, issue, rank)
            if not repo.apply_move(db, project_id, issue, state_id, data.reason, day, rank):
                raise StaleVersion
            version = issue["version"] + 1
            event_type = {"block": "issue.blocked", "unblock": "issue.unblocked"}.get(
                data.target, "issue.moved")
            payload = {"from": issue["code"], "to": data.target if "id" in target else issue["code"],
                       "version": version, "blocked": bool(data.reason), "reason": data.reason}
            if data.target == "done" and data.accepted is not None:
                payload["accepted"] = data.accepted
            if rank != issue["rank"]:
                payload["changes"] = {"rank": [issue["rank"], rank]}
            event = repo.audit(db, project_id, event_type, payload, issue["id"])
            if issue.get("sprint_id"):
                repo.touch_sprint(db, issue["sprint_id"])
            return Moved(issue["id"], version, event)

    def comment(self, project_id: int, number: int, data: IssueComment) -> int:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            rows = repo.issues(db, project_id, number)
            if not rows:
                raise NotFound
            issue_id = rows[0]["id"]
            prior = repo.prior_comment(db, data.command_id)
            if prior:
                if prior["issue_id"] != issue_id or prior["message"] != data.message:
                    raise CommentConflict
                return prior["event_id"]
            event = repo.audit(db, project_id, "issue.commented",
                               {"command_id": data.command_id}, issue_id)
            repo.insert_comment(db, event, data.command_id, data.message)
            return event

    def plan_work(self, project_id: int, number: int, data: WorkPlan):
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            rows = repo.issues(db, project_id, number)
            if not rows:
                raise NotFound
            if rows[0]["version"] != data.expected_version:
                raise StaleVersion
            if not work.save(db, rows[0], data):
                raise InvalidMove

    def edit_details(self, project_id: int, number: int, data: IssueDetails) -> None:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            rows = repo.issues(db, project_id, number)
            if not rows:
                raise NotFound
            issue = rows[0]
            if issue["version"] != data.expected_version:
                raise StaleVersion
            if "service_class" in data.model_fields_set and issue["methodology"] not in FLOW_METHODS:
                raise InvalidMove
            if data.assignee and work.stages(db, issue["id"]):
                raise InvalidMove
            if data.start_date and data.due_date and data.start_date > data.due_date:
                raise InvalidMove
            by_number = {row["number"]: row["id"] for row in repo.related_issues(db, issue)}
            try:
                ids = {by_number[int(n)] for n in data.predecessors.split(", ") if n}
            except KeyError:
                raise InvalidMove from None
            links = ids.copy()
            if data.parent_id is not None:
                if data.parent_id not in by_number.values():
                    raise InvalidMove
                links.add(data.parent_id)
            if links and links & repo.forbidden_links(db, project_id, issue["id"]):
                raise InvalidMove
            issue["predecessors"] = repo.predecessors(db, issue)
            if data.predecessors != issue["predecessors"]:
                repo.replace_dependencies(db, issue, ids)
            self._record_edit(db, project_id, issue, data.model_dump(exclude={"expected_version"}, exclude_unset=True))

    @staticmethod
    def record_dependency_edit(db, issue):
        updated = repo.predecessors(db, issue)
        if len(updated) > 1000:
            raise InvalidMove
        IssueService._record_edit(db, issue["project_id"], issue, {"predecessors": updated})

    def refine(self, project_id: int, number: int, data: BacklogEdit) -> None:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            rows = repo.issues(db, project_id)
            current = next((row for row in rows if row["number"] == number), None)
            if current is None:
                raise NotFound
            if current["version"] != data.expected_version:
                raise StaleVersion
            if data.rank > len(rows):
                raise InvalidMove
            if data.epic_id is not None and (current["type"] == "Epic" or not any(
                row["id"] == data.epic_id and row["type"] == "Epic" for row in rows
            )):
                raise InvalidMove

            self._shift_ranks(db, project_id, current, data.rank, rows)
            self._record_edit(db, project_id, current, data.model_dump(exclude={"expected_version"}))

    def _shift_ranks(self, db, project_id: int, current: dict, target: int,
                     rows: list[dict] | None = None) -> None:
        source = current["rank"]
        if source == target:
            return
        if rows is None:
            rows = repo.issues(db, project_id)
        if not 1 <= target <= len(rows):
            raise InvalidMove
        # The caller writes the final position and version in this transaction.
        repo.park_rank(db, current["id"], len(rows) + 1)
        step = 1 if target > source else -1
        for rank in range(source + step, target + step, step):
            self._record_edit(db, project_id, rows[rank - 1], {"rank": rank - step})

    @staticmethod
    def _record_edit(db, project_id: int, issue: dict, values: dict, *, closing=False, ready=None) -> Moved | None:
        changes = {key: [issue[key], value] for key, value in values.items() if issue[key] != value}
        if not changes:
            return
        if not repo.refine(db, issue, values):
            raise StaleVersion
        event = repo.audit(db, project_id, "issue.refined", {
            "version": issue["version"] + 1, "state": issue["code"],
            "reason": issue["reason"], "changes": changes,
            **({"ready": ready} if ready is not None else {}),
        }, issue["id"])
        sid = issue["sprint_id"]
        if "sprint_id" in changes and not closing:
            target = values["sprint_id"]
            repo.scope_event(db, issue, event, target or sid, "add" if target else "remove", issue["sp"])
        elif sid and "sp" in changes:
            repo.scope_event(db, issue, event, sid, "reestimate", values["sp"])
        return Moved(issue["id"], issue["version"] + 1, event)


def sprint_points(items: list[dict], field="sp") -> int | None:
    points = [item[field] for item in items if item[field] is not None]
    return sum(points) if points else None


def scrum_project(db, pid):
    db.row_factory = Row
    projects = repo.projects(db, pid)
    if not projects or projects[0]["methodology"] not in ("Scrum", "Scrumban"):
        raise NotFound
    return projects[0]


@dataclass
class SprintService:
    path: Path

    def planning(self, pid: int) -> dict:
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            project = scrum_project(db, pid)
            issues = repo.issues(db, pid)
            sprints = repo.sprints(db, pid)
            for s in sprints:
                s.update(history=[], snapshot=[], members=[])
            by_id = {s["id"]: s for s in sprints}
            repo.sprint_history(db, pid, by_id)
            available = []
            for issue in issues:
                if issue["sprint_id"]:
                    by_id[issue["sprint_id"]]["members"].append(issue)
                elif issue["category"] not in ("done", "cancelled") and issue["type"] != "Epic":
                    available.append(issue)
            for s in sprints:
                s["scope"] = sprint_points(s["snapshot"] if s["closed"] else s["members"])
                s["credit"] = sprint_points(s["snapshot"], "credit")
            return dict(project=project, virtual_date=repo.virtual_date(db), sprints=sprints,
                        available=available, rules=repo.scrum_rules(db, pid))

    def plan(self, pid: int, data: SprintPlan) -> int:
        with unit_of_work(self.path) as db:
            scrum_project(db, pid)
            if data.start_date >= data.end_date or data.start_date.isoformat() < repo.virtual_date(db):
                raise InvalidMove
            return repo.plan_sprint(db, pid, data.model_dump(mode="json"))

    def _current(self, db, pid, sid, data):
        scrum_project(db, pid)
        sprint = next((s for s in repo.sprints(db, pid) if s["id"] == sid), None)
        if not sprint:
            raise NotFound
        if sprint["version"] != data.expected_version:
            raise StaleVersion
        if sprint["closed"]:
            raise InvalidMove
        return sprint

    def change_scope(self, pid: int, sid: int, data: SprintMember, *, add: bool):
        with unit_of_work(self.path) as db:
            self._current(db, pid, sid, data)
            rows = repo.issues(db, pid, data.number)
            if not rows:
                raise NotFound
            issue = rows[0]
            if issue["version"] != data.issue_version:
                raise StaleVersion
            if issue["sprint_id"] != (None if add else sid):
                raise InvalidMove
            if add and (issue["type"] == "Epic" or issue["category"] in ("done", "cancelled")):
                raise InvalidMove
            if add:
                confirm(repo.scrum_rules(db, pid), "dor", data.ready)
            IssueService._record_edit(db, pid, issue, {"sprint_id": sid if add else None},
                                      ready=data.ready if add else None)

    def start(self, pid: int, sid: int, data: Versioned):
        with unit_of_work(self.path) as db:
            sprint = self._current(db, pid, sid, data)
            if not sprint["start_date"] <= repo.virtual_date(db) <= sprint["end_date"]:
                raise InvalidMove
            if any(s["state"] == "active" for s in repo.sprints(db, pid)):
                raise InvalidMove
            members = [i for i in repo.issues(db, pid) if i["sprint_id"] == sid]
            baseline = sprint_points(members)
            if baseline is not None and baseline > 2**63 - 1:
                raise InvalidMove
            repo.start_sprint(db, pid, sid, baseline)

    def close(self, pid: int, sid: int, data: Versioned):
        with unit_of_work(self.path) as db:
            sprint = self._current(db, pid, sid, data)
            if sprint["state"] != "active" or repo.virtual_date(db) < sprint["started"]:
                raise InvalidMove
            issues = repo.issues(db, pid)
            parents = {i["parent_id"] for i in issues}
            acceptances = repo.sprint_acceptances(db, sprint)
            returned = []
            for i in issues:
                if i["sprint_id"] != sid:
                    continue
                credit = acceptance = None
                record = acceptances.get(i["id"])
                if i["category"] == "done" and record and record["last_done"] > record["joined"]:
                    acceptance = record["last_done"]
                    if i["id"] not in parents and record["first_done"] > record["joined"]:
                        credit = i["sp"]
                repo.snapshot(db, i, credit, acceptance)
                if i["category"] not in ("done", "cancelled"):
                    returned.append(i["number"])
                IssueService._record_edit(db, pid, i, {"sprint_id": None}, closing=True)
            repo.close_sprint(db, pid, sid, returned)


@dataclass
class ScrumService:
    path: Path

    def configure(self, pid: int, data: ScrumRules):
        with unit_of_work(self.path) as db:
            scrum_project(db, pid)
            if repo.scrum_rules(db, pid)["version"] != data.expected_version:
                raise StaleVersion
            values = data.model_dump(exclude={"expected_version"})
            repo.save_rules(db, pid, values | {"version": data.expected_version + 1})

    @staticmethod
    def _context(db, pid, number):
        project = scrum_project(db, pid)
        issues = repo.issues(db, pid, number)
        if not issues or issues[0]["type"] == "Epic":
            raise NotFound
        issue = issues[0]
        return dict(project=project, issue=issue, latest=repo.poker_round(db, issue),
                    virtual_date=repo.virtual_date(db))

    def poker(self, pid: int, number: int) -> dict:
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            return self._context(db, pid, number)

    def estimate(self, pid: int, number: int, data: PokerCard, *, agree: bool):
        with unit_of_work(self.path) as db:
            context = self._context(db, pid, number)
            issue, latest = context["issue"], context["latest"]
            if issue["version"] != data.expected_version or latest["revision"] != data.revision:
                raise StaleVersion
            if issue["category"] in ("done", "cancelled"):
                raise InvalidMove
            if agree:
                if not latest["open"] or not latest["revealed"] or data.seats is not None:
                    raise InvalidMove
                repo.agreement(db, issue, latest["id"], data.card)
                IssueService._record_edit(db, pid, issue, {"sp": data.card})
            else:
                continuing = latest["open"] and not latest["revealed"]
                if continuing != (data.seats is None):
                    raise InvalidMove
                repo.vote(db, issue, latest, data.card, data.seats)


@dataclass
class PhaseService:
    path: Path

    @staticmethod
    def _plan(db, pid: int) -> dict:
        db.row_factory = Row
        projects = repo.projects(db, pid)
        if not projects or projects[0]["methodology"] not in ("Waterfall", "Hybrid"):
            raise NotFound
        plan = repo.phase_plan(db, pid)
        current = next((p["position"] for p in plan["phases"] if not p["accepted_on"]), None)
        return plan | {"project": projects[0], "virtual_date": repo.virtual_date(db), "current": current}

    def planning(self, pid: int) -> dict:
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            return self._plan(db, pid)

    def apply(self, pid: int, action: str, data: dict) -> None:
        schema = {"add": PhaseDraft, "remove": PhaseTarget, "baseline": Versioned,
                  "gate": PhaseGate, "request": PhaseChange, "approve": PhaseTarget,
                  "reject": PhaseTarget}.get(action)
        if not schema or not self.path.is_file():
            raise NotFound
        command = schema.model_validate(data)
        with unit_of_work(self.path) as db:
            plan = self._plan(db, pid)
            if command.expected_version != plan["version"]:
                raise StaleVersion
            values = command.model_dump(exclude={"expected_version"})
            self._validate(plan, action, values)
            values["version"] = plan["version"] + 1
            repo.save_phase_action(db, pid, action, values, plan["virtual_date"])

    @staticmethod
    def _validate(plan: dict, action: str, values: dict) -> None:
        phases, day = plan["phases"], plan["virtual_date"]
        if action in ("add", "remove", "baseline"):
            if plan["approved_on"]:
                raise InvalidMove
            if action == "add":
                if values["due"] < day or (phases and values["due"] < phases[-1]["due"]):
                    raise InvalidMove
                values["position"] = len(phases) + 1
            elif action == "remove":
                if values["position"] != len(phases):
                    raise InvalidMove
            elif not phases or phases[0]["due"] < day:
                raise InvalidMove
            return

        pos = values["position"]
        if not plan["approved_on"] or pos > len(phases):
            raise InvalidMove
        phase = phases[pos - 1]
        if phase["accepted_on"]:
            raise InvalidMove
        pending = phase["pending"]
        if action == "gate":
            if pending or pos != plan["current"]:
                raise InvalidMove
        elif action == "reject":
            if not pending:
                raise InvalidMove
            values["change_id"] = pending["id"]
        else:
            if action == "approve":
                if not pending:
                    raise InvalidMove
                values.update(change_id=pending["id"], due=pending["due"])
            elif pending:
                raise InvalidMove
            due = values["due"]
            if (due == phase["due"] or due < day or (pos > 1 and due < phases[pos - 2]["due"])
                    or (pos < len(phases) and due > phases[pos]["due"])):
                raise InvalidMove
            values["previous_due"] = phase["due"]


@dataclass(frozen=True)
class RequirementService:
    path: Path

    @staticmethod
    def _plan(db, pid):
        db.row_factory = Row
        projects = repo.projects(db, pid)
        if not projects:
            raise NotFound
        return repo.requirement_plan(db, pid) | {
            "project": projects[0], "virtual_date": repo.virtual_date(db),
            "available": repo.requirement_issues(db, pid),
        }

    def planning(self, pid):
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            return self._plan(db, pid)

    def apply(self, pid, action, data):
        schema = {"goal": SmartGoal, "add": RequirementDraft, "revise": RequirementRevision,
                  "approve": RequirementTarget}.get(action)
        if not schema or not self.path.is_file():
            raise NotFound
        command = schema.model_validate(data)
        with unit_of_work(self.path) as db:
            plan = self._plan(db, pid)
            project, groups = plan["project"], plan["groups"]
            if command.expected_version != project["version"]:
                raise StaleVersion
            values = command.model_dump(mode="json", exclude={"expected_version"})
            day = plan["virtual_date"]
            issue_ids = []
            if action == "goal":
                if values["due"] < day:
                    raise InvalidMove
                values.update(version=len(plan["goals"]) + 1, previous_goal=project["goal"])
            elif action == "add":
                values.update(number=max(groups, default=0) + 1, revision=1)
            else:
                if command.number not in groups:
                    raise NotFound
                current = groups[command.number][0]
                if action == "approve" and current["approved_on"]:
                    raise InvalidMove
                values["revision"] = current["revision"] + (1 if action == "revise" else 0)
            if action in ("add", "revise") and command.links:
                lookup = {f"{project['key']}-{i['number']}": i["id"] for i in plan["available"]}
                keys = [key.strip().upper() for key in command.links.split(",")]
                if len(set(keys)) != len(keys) or any(k not in lookup for k in keys):
                    raise InvalidMove
                issue_ids = [lookup[k] for k in keys]
                values["links"] = ", ".join(keys)
            repo.save_requirement(db, pid, action, values, day, issue_ids)
