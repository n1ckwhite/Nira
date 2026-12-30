from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from sqlite3 import Row

from app.db.connection import connect
from app.db.uow import unit_of_work
from app.modules.projects import repository as projects
from app.modules.projects.service import NotFound, StaleVersion

from . import repository as repo
from .capacity import CapacityError, capacity, default_minutes, period
from .schemas import Absence, Company, Edit, Meeting, Member, Minutes, Profile, ProfileFields, ROLES


KINDS = {"workday": "Рабочий день", "vacation": "Отпуск", "sick": "Больничный",
         "other": "Прочая занятость", "overtime": "Согласованная переработка",
         "meeting": "Встреча", "allocation": "Распределение на проект"}


def calendar_date(value):
    try:
        day = date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    except (ValueError, TypeError):
        pass
    raise CapacityError("Проверьте дату календаря.")


def company_workdays(db, first):
    return repo.workdays(db, projects.WORKSPACE, first)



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
            workday = repo.workdays(db, projects.WORKSPACE, day, day).get(day, default_minutes(date.fromisoformat(day)))
            rows = repo.entries(db, projects.WORKSPACE, day, day)
            for person in people.values():
                if person["active"]:
                    person["capacity"] = capacity(workday, rows.get((day, person["id"]), []))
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
                if action == "leave":
                    today = projects.virtual_date(db)
                    if repo.has_reservations(db, projects.WORKSPACE, pid, command.employee_id, today):
                        raise InvalidMembership("Сначала снимите распределение и встречи проекта с текущего дня.")
                    if len(person["projects"]) == 1:
                        pending = repo.pending_commitment(db, projects.WORKSPACE, command.employee_id, today)
                        if pending:
                            day, kind = pending
                            raise InvalidMembership(
                                f"Перед выходом из последнего проекта отмените запись «{KINDS[kind]}» за {day}."
                            )
            return record_command(db, pid, company, action, command)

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

    def availability(self, employee, day):
        target = calendar_date(day)
        if not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.row_factory = Row
            db.execute("BEGIN")
            people = repo.directory(db, projects.WORKSPACE)
            if employee not in people:
                raise NotFound
            workday = repo.workdays(db, projects.WORKSPACE, day, day).get(day, default_minutes(target))
            rows = repo.entries(db, projects.WORKSPACE, day, day).get((day, employee), [])
            return capacity(workday, rows) if people[employee]["active"] else capacity(0, [])

    def calendar(self, pid, day=None, view="week"):
        if view not in ("week", "month") or not self.path.is_file():
            raise NotFound
        with connect(self.path) as db:
            db.execute("BEGIN")
            project, company, people = self._context(db, pid)
            today = projects.virtual_date(db)
            try:
                selected = calendar_date(today if day is None else day)
            except CapacityError as exc:
                raise NotFound from exc
            days = period(selected, view)
            first, last = days[0].isoformat(), days[-1].isoformat()
            overrides = repo.workdays(db, projects.WORKSPACE, first, last)
            rows = repo.entries(db, projects.WORKSPACE, first, last)
        members = [p for p in people.values() if pid in p["projects"]]
        agenda = []
        for target in days:
            key = target.isoformat()
            workday = overrides.get(key, default_minutes(target))
            events = []
            for person in members:
                items = rows.get((key, person["id"]), [])
                events.extend(dict(item, name=person["name"]) for item in items)
                if target == selected:
                    person["capacity"] = capacity(workday, items)
                    person["assigned"] = sum(i["minutes"] for i in items
                                             if i["project_id"] == pid and i["kind"] == "allocation")
            agenda.append(dict(day=key, minutes=workday, weekday="Пн Вт Ср Чт Пт Сб Вс".split()[target.weekday()],
                               events=sorted(events, key=lambda e: e["start_minute"])))
        return dict(project=project, company=company, people=members, virtual_date=today, day=selected.isoformat(),
                    workday=overrides.get(selected.isoformat(), default_minutes(selected)), agenda=agenda,
                    previous=(days[0] - timedelta(days=1)).isoformat() if days[0] > date.min else None,
                    following=(days[-1] + timedelta(days=1)).isoformat() if days[-1] < date.max else None,
                    view=view, kinds=KINDS)

    def schedule(self, pid, day, eid, kind, data):
        if kind not in KINDS or not self.path.is_file():
            raise NotFound
        schema = Meeting if kind == "meeting" else Absence if kind in ("vacation", "sick") else Minutes
        command = schema.model_validate(data)
        first = calendar_date(day)
        last = calendar_date(command.until) if isinstance(command, Absence) and command.until else first
        if not 0 <= (last - first).days < 366:
            raise CapacityError("Укажите период от 1 до 366 дней включительно.")
        start = 0
        if isinstance(command, Meeting):
            start = int(command.start[:2]) * 60 + int(command.start[3:])
            if start + command.minutes > 1440:
                raise CapacityError("Встреча должна завершиться в пределах суток.")
        workspace = projects.WORKSPACE
        owner = pid if kind in ("meeting", "allocation") else None
        with unit_of_work(self.path) as db:
            _, company, people = self._context(db, pid)
            if command.expected_version != company["version"]:
                raise StaleVersion
            if not company["name"] or day < projects.virtual_date(db):
                raise CapacityError("Создайте компанию и выберите текущую или будущую дату.")
            if eid is not None or kind != "workday":
                if eid not in people or pid not in people[eid]["projects"] or not people[eid]["active"]:
                    raise CapacityError("Выберите активного участника проекта.")
            if kind == "workday":
                eid = None  # The selected employee is only a navigation filter.
                repo.set_workday(db, workspace, day, command.minutes)
            else:
                for offset in range((last - first).days + 1):
                    key = (first + timedelta(days=offset)).isoformat()
                    repo.set_entry(db, workspace, eid, key, kind, owner, start, command.minutes)
            overrides = repo.workdays(db, workspace, day, last.isoformat())
            for (key, employee), items in repo.entries(db, workspace, day, last.isoformat()).items():
                if eid is None or eid == employee:
                    try:
                        capacity(overrides.get(key, default_minutes(date.fromisoformat(key))), items)
                    except CapacityError as exc:
                        raise CapacityError(f'{key} · {people[employee]["name"]}. {exc}') from exc
            version = company["version"] + 1
            event = projects.audit(db, pid, "calendar." + kind, dict(day=day, employee_id=eid, version=version,
                                  **command.model_dump(exclude={"expected_version"})))
            repo.bump_version(db, workspace)
            return dict(version=version, event_id=event)


def record_command(db, pid, company, action, command):
    values = command.model_dump(exclude={"expected_version"})
    if isinstance(command, ProfileFields):
        values["employee_id"] = repo.save_profile(db, projects.WORKSPACE, values)
    result = dict(values, version=company["version"] + 1)
    event = projects.audit(db, pid, "company." + action, result)
    repo.record_change(db, projects.WORKSPACE, pid, action, values, event)
    return dict(event_id=event, version=result["version"], employee_id=values.get("employee_id"))


def daily_capacity(db, workspace, day, minutes):
    entries = repo.entries(db, workspace, day, day)
    return [dict(employee_id=eid, **capacity(minutes, entries.get((day, eid), [])))
            for eid in repo.active_employees(db, workspace)]


def reserve_meeting(db, mid, pid, members, day, start, minutes, version):
    """Validate all participants against the same company calendar before inserting any slots."""
    workspace = projects.WORKSPACE
    if repo.company(db, workspace)["version"] != version:
        raise StaleVersion
    workday = repo.workdays(db, workspace, day, day).get(day, default_minutes(calendar_date(day)))
    if day < projects.virtual_date(db) or start + minutes > 1440:
        raise CapacityError("Выберите текущую или будущую дату и время в пределах суток.")
    rows = repo.entries(db, workspace, day, day)
    slot = dict(kind="meeting", start_minute=start, minutes=minutes)
    for eid in members:
        capacity(workday, [*rows.get((day, eid), []), slot])
    repo.reserve_meeting(db, workspace, mid, pid, members, day, start, minutes)
    repo.bump_version(db, workspace)
