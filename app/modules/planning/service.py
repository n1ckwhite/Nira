from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.projects import repository as projects
from app.modules.projects.service import NotFound, StaleVersion

from . import repository as repo
from .domain import InvalidPackage, estimate, tree
from .schemas import Add, Analog, Expert, Link, Move, Pert


@dataclass(frozen=True)
class PlanningService:
    path: Path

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
