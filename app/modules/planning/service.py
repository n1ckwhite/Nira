from itertools import islice
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.projects import repository as projects
from app.modules.projects.service import InvalidMove, IssueService, NotFound, StaleVersion

from . import repository as repo
from .domain import InvalidDependency, compute_cpm, InvalidPackage, estimate, tree
from .schemas import Add, Analog, Expert, Link, Move, Pert
from .schemas import Dependency, Duration, FinishStart, ScheduledIssue


@dataclass(frozen=True)
class PlanningService:
    path: Path
    compute_cpm = staticmethod(compute_cpm)

    @staticmethod
    def validate_wbs(nodes):
        return tree(nodes)

    @staticmethod
    def _project(db, pid):
        db.row_factory = Row
        rows = projects.projects(db, pid)
        if not rows:
            raise NotFound
        return rows[0]

    def planning(self, pid, selected=None):
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            project = self._project(db, pid)
            nodes = repo.packages(db, pid)
            if selected is not None and selected not in nodes:
                raise NotFound
            available = []
            for issue in repo.issue_links(db, pid).values():
                if issue["node_id"] is None:
                    available.append(issue)
                else:
                    nodes[issue["node_id"]]["issues"].append(issue)
            plan = self.validate_wbs(nodes)
            current = nodes.get(selected) or next(iter(plan["ordered"]), None)
            return plan | {"project": project, "virtual_date": projects.virtual_date(db),
                           "current": current, "available": available}

    def apply(self, pid, action, data):
        schema = {"add": Add, "move": Move, "link": Link, "unlink": Link,
                  "expert": Expert, "analog": Analog, "pert": Pert}.get(action)
        if not schema or not self.path.is_file():
            raise NotFound
        command = schema.model_validate(data)
        values = command.model_dump(exclude={"expected_version"})
        with unit_of_work(self.path) as db:
            project = self._project(db, pid)
            if command.expected_version != project["version"]:
                raise StaleVersion
            nodes = repo.packages(db, pid)
            node = nodes.get(values.get("node_id"))
            if action != "add" and not node:
                raise InvalidPackage("Выберите пакет этого проекта.")
            if action in ("add", "move"):
                if command.parent_id is not None and command.parent_id not in nodes:
                    raise InvalidPackage("Выберите родительский пакет этого проекта.")
                if action == "move":
                    values["previous_parent_id"] = node["parent_id"]
                    node["parent_id"] = command.parent_id
                    self.validate_wbs(nodes)
            elif action in ("link", "unlink"):
                issue = repo.issue_links(db, pid).get(command.issue_id)
                expected = None if action == "link" else command.node_id
                if not issue or issue["node_id"] != expected:
                    raise InvalidPackage("Проверьте проект и текущую привязку задачи.")
            else:
                self.validate_wbs(nodes)
                if not node["leaf"]:
                    raise InvalidPackage("Оценивать можно только пакеты без дочерних работ.")
                values["result_minutes"] = estimate(action, values)
            repo.change(db, pid, action, values)
            event = projects.audit(db, pid, "wbs." + action, values)
            if "result_minutes" in values:
                repo.record_estimate(db, pid, event, action, values)
            return values["node_id"]

    def schedule(self, pid):
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            project = self._project(db, pid)
            issues, edges = repo.network(db, pid)
            day = projects.virtual_date(db)
        durations = {i: row["days"] for i, row in issues.items() if row["days"] is not None}
        missing = sorted({i for pair in edges for i in pair} - durations.keys())
        if missing:
            plan = dict(times={}, paths=[], critical=set(), horizon=None)
        else:
            plan = self.compute_cpm(durations, edges)
            plan["paths"] = list(islice(plan["paths"], 21))
        plan["missing"] = missing
        plan["scheduled"] = durations
        return plan | dict(project=project, virtual_date=day, issues=issues, edges=edges)

    def link_dependency(self, pid, data):
        self.change_schedule(pid, "link", data)

    def change_schedule(self, pid, action, data):
        schema = {"duration": Duration, "remove": ScheduledIssue,
                  "link": FinishStart, "unlink": Dependency}.get(action)
        if not schema or not self.path.is_file():
            raise NotFound
        command = schema.model_validate(data)
        values = command.model_dump(exclude={"expected_version"})
        with unit_of_work(self.path) as db:
            project = self._project(db, pid)
            if command.expected_version != project["version"]:
                raise StaleVersion
            issues, edges = repo.network(db, pid)
            durations = {i: row["days"] for i, row in issues.items() if row["days"] is not None}
            if action in ("duration", "remove"):
                i = command.issue_id
                if i not in issues or (action == "remove" and i not in durations):
                    raise InvalidDependency("Проверьте выбранную задачу проекта.")
                values["previous_days"] = issues[i]["days"]
                if action == "remove" and any(i in pair for pair in edges):
                    raise InvalidDependency("Сначала удалите зависимости этой задачи.")
            else:
                pair = command.predecessor, command.successor
                if action == "link":
                    if pair in edges:
                        raise InvalidDependency("Эта зависимость уже существует.")
                    if not all(i in durations for i in pair):
                        raise InvalidDependency("Обе задачи должны входить в план проекта.")
                    if command.predecessor in projects.forbidden_links(db, pid, command.successor):
                        raise InvalidDependency("Связь создаёт цикл зависимостей или иерархии задач.")
                else:
                    if pair not in edges:
                        raise InvalidDependency("Зависимость не найдена в плане.")
                    values["lag"] = edges[pair]
                issue = projects.issues(db, pid, issues[command.successor]["number"])[0]
                issue["predecessors"] = projects.predecessors(db, issue)
            repo.save_schedule(db, pid, action, values)
            if action in ("link", "unlink"):
                try:
                    IssueService.record_dependency_edit(db, issue)
                except InvalidMove as exc:
                    raise InvalidDependency("Список предшественников слишком длинный.") from exc
            projects.audit(db, pid, "cpm." + action, values)
