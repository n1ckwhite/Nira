from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.projects import repository as projects
from app.modules.projects.service import NotFound, StaleVersion

from . import repository as repo
from .schemas import Company, Edit, Member, Profile, ROLES


class InvalidMembership(ValueError):
    pass


@dataclass(frozen=True)
class CompanyService:
    path: Path

    @staticmethod
    def _context(db, pid):
        db.row_factory = Row
        rows = projects.projects(db, pid)
        if not rows:
            raise NotFound
        return rows[0], repo.company(db, projects.WORKSPACE), repo.directory(db, projects.WORKSPACE)

    @staticmethod
    def validate_filters(scope, role):
        if scope not in ("project", "company") or (role and role not in ROLES):
            raise NotFound

    def team(self, pid, scope="project", role="", employee=None):
        self.validate_filters(scope, role)
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            project, company, people = self._context(db, pid)
            day = projects.virtual_date(db)
        if employee is not None and employee not in people:
            raise NotFound
        roster = [p for p in people.values() if (scope == "company" or pid in p["projects"])
                  and (not role or p["role"] == role)]
        return dict(project=project, company=company, people=roster, current=people.get(employee),
                    virtual_date=day, roles=ROLES, scope=scope, role=role)

    def apply(self, pid, action, data):
        schema = {"company": Company, "create": Profile, "edit": Edit, "join": Member,
                  "leave": Member, "activate": Member, "deactivate": Member}.get(action)
        if not schema or not self.path.is_file():
            raise NotFound
        command = schema.model_validate(data)
        values = command.model_dump(exclude={"expected_version"})
        with unit_of_work(self.path) as db:
            _, company, people = self._context(db, pid)
            if command.expected_version != company["version"]:
                raise StaleVersion
            if action != "company" and not company["name"]:
                raise InvalidMembership("Сначала создайте компанию.")
            if isinstance(command, Member):
                person = people.get(command.employee_id)
                if not person:
                    raise InvalidMembership("Сотрудник не найден в компании.")
                self._validate(person, pid, action)
            if isinstance(command, Profile):
                values["employee_id"] = repo.save_profile(db, projects.WORKSPACE, values)
            result = dict(values, version=company["version"] + 1)
            event = projects.audit(db, pid, "company." + action, result)
            repo.record_change(db, projects.WORKSPACE, pid, action, values, event)
            return dict(event_id=event, version=result["version"], employee_id=values.get("employee_id"))

    @staticmethod
    def _validate(person, pid, action):
        member = pid in person["projects"]
        if action == "join" and (member or not person["active"]):
            raise InvalidMembership("Добавить можно только активного сотрудника вне этой команды.")
        if action == "leave" and not member:
            raise InvalidMembership("Сотрудник не входит в эту команду.")
        if action == "deactivate" and (person["projects"] or not person["active"]):
            raise InvalidMembership("Сначала исключите активного сотрудника из всех проектов.")
        if action == "activate" and person["active"]:
            raise InvalidMembership("Профиль уже активен.")
