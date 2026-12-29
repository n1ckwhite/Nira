from dataclasses import dataclass
from datetime import date
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work

from . import repository as repo
from .schemas import BacklogEdit, BoardMove, IssueComment, IssueCreate, IssueDetails, IssueMove, ProjectCreate, WipLimit


class CommentConflict(Exception):
    pass


class InvalidMove(Exception):
    pass


class WipFull(Exception):
    pass


class StaleVersion(Exception):
    pass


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


@dataclass
class ProjectService:
    path: Path

    def create(self, data: ProjectCreate) -> Created:
        with unit_of_work(self.path) as db:
            repo.initialize_workspace(db, date.today().isoformat())
            project_id = repo.insert_project(db, data)
            if project_id is None:
                raise DuplicateKey
            repo.copy_workflow(db, project_id)
            event = repo.audit(db, project_id, "project.created", data.model_dump() | {"state": "Draft"})
            return Created(project_id, event)

    def overview(self) -> dict:
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.row_factory = Row
            return {"projects": repo.projects(db), "virtual_date": repo.virtual_date(db)}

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
                issue["moves"] = available_moves(issue, repo.transitions(db, issue["state_id"]))
                issue["predecessors"] = repo.predecessors(db, issue)
                issue["related"] = repo.related_issues(db, issue)
                issue["comments"] = repo.comments(db, issue, day)
                issue["history"] = repo.issue_history(db, issue["id"], day)
            result = {"project": projects[0], "issues": issues, "virtual_date": day}
            if listing:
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
            issue_id, number = repo.insert_issue(db, project_id, data)
            payload = data.model_dump() | {"number": number, "state": "backlog"}
            event = repo.audit(db, project_id, "issue.created", payload, issue_id)
            return Created(issue_id, event, number)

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
            if rank != issue["rank"]:
                payload["changes"] = {"rank": [issue["rank"], rank]}
            event = repo.audit(db, project_id, event_type, payload, issue["id"])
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

    def edit_details(self, project_id: int, number: int, data: IssueDetails) -> None:
        with unit_of_work(self.path) as db:
            db.row_factory = Row
            rows = repo.issues(db, project_id, number)
            if not rows:
                raise NotFound
            issue = rows[0]
            if issue["version"] != data.expected_version:
                raise StaleVersion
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
    def _record_edit(db, project_id: int, issue: dict, values: dict) -> Moved | None:
        changes = {key: [issue[key], value] for key, value in values.items() if issue[key] != value}
        if not changes:
            return
        if not repo.refine(db, issue, values):
            raise StaleVersion
        event = repo.audit(db, project_id, "issue.refined", {
            "version": issue["version"] + 1, "state": issue["code"],
            "reason": issue["reason"], "changes": changes,
        }, issue["id"])
        return Moved(issue["id"], issue["version"] + 1, event)
