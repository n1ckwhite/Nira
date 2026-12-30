"""Read-only report filters and chart coordinates for the project workspace."""
from datetime import date, timedelta
from sqlite3 import Row

from app.db.connection import connect
from app.modules.management.budget import earned_value, money
from app.modules.projects import repository as projects
from app.modules.projects.service import NotFound

from .service import MAX_FLOW_DAYS, MetricsService

STATUSES = {
    "backlog": ("Бэклог", "neutral"), "todo": ("К выполнению", "muted"),
    "in_progress": ("В работе", "info"), "code_review": ("Проверка кода", "review"),
    "qa": ("QA", "warning"), "done": ("Готово", "success"), "cancelled": ("Отменено", "danger"),
}


def period(start, end, today):
    last = date.fromisoformat(end)
    first = (date.fromisoformat(start) if start is not None else
             last - timedelta(days=min(13, last.toordinal() - 1)))
    if (last.isoformat() != end or (start is not None and first.isoformat() != start)
            or end > today or not 0 <= (last - first).days < MAX_FLOW_DAYS):
        raise ValueError
    return first.isoformat()


def trend(days, fields):
    """Break lines at unknown values and retain isolated observations."""
    top = max((getattr(day, key) or 0 for day in days for key in fields), default=0) or 1
    series = []
    first, second = fields
    for key in fields:
        points = []
        segments = []
        for i, day in enumerate(days):
            value = getattr(day, key)
            if value is None:
                continue
            x = round(720 * i / (len(days) - 1), 2) if len(days) > 1 else 360
            y = round(160 * (1 - value / top), 2)
            move = not i or getattr(days[i - 1], key) is None
            segments.append(f"{'M' if move else 'L'}{x},{y}")
            # Draw coincident points once, above both lines, using the actual SP label.
            actual = getattr(day, first)
            shared = actual == getattr(day, second)
            if not shared or key == second:
                points.append((x, y, day.day, shared, actual if shared else value))
        series.append((" ".join(segments), points))
    return top, series


def report_context(path, pid, sid, query):
    if not path.is_file():
        raise NotFound
    with connect(path) as db:
        db.row_factory = Row
        db.execute("BEGIN")
        choices = projects.projects(db)
        project = next((p for p in choices if p["id"] == pid), None)
        if not project:
            raise NotFound
        today = projects.virtual_date(db)
        scrum = project["methodology"] in ("Scrum", "Scrumban")
        sprints = projects.sprints(db, pid) if scrum else []
    if sid is not None and not any(s["id"] == sid for s in sprints):
        raise NotFound
    end = query.get("end", today)
    context = dict(project=project, projects=choices, virtual_date=today, sprints=sprints,
                   scrum=scrum, sid=sid, start=query.get("start", ""), end=end, limit=MAX_FLOW_DAYS)
    try:
        if any(k not in {"start", "end", "sprint"} or len(query.getlist(k)) != 1 for k in query):
            raise ValueError
        start = period(query.get("start"), end, today)
    except ValueError:
        context["error"] = f"Проверьте фильтры. Выберите от 1 до {MAX_FLOW_DAYS} дней по {today} включительно."
        return context
    context["start"] = start
    service = MetricsService(path)
    if sid is None:
        with connect(path) as db:
            db.row_factory = Row
            db.execute("BEGIN")
            context.update(evm=earned_value(db, pid, end), money=money)
            flow = service.flow_in_transaction(db, pid, start, end)
        context.update(flow=flow, statuses=STATUSES, peak=max(d.scope_count for d in flow.days))
    else:
        try:
            sprint = service.scrum(pid, sid, end)
        except NotFound:
            # Membership was verified above. The planning event is after the cutoff.
            context["unplanned"] = True
            return context
        days = [d for d in sprint.days if d.day >= start]
        context.update(sprint=sprint, days=days,
                       burnup=trend(days, ("scope_sp", "done_sp")),
                       burndown=trend(days, ("remaining_sp", "ideal_sp")))
    return context
