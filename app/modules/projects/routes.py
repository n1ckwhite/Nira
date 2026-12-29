from pathlib import Path
from typing import get_args
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.core.forms import FormData, is_partial

from .schemas import BacklogEdit, IssueCreate, IssueMove, IssueType, Methodology, Priority, ProjectCreate
from .service import DuplicateKey, InvalidMove, IssueService, NotFound, ProjectService, StaleVersion

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[2] / "templates")
templates.env.globals.update(methodologies=get_args(Methodology), types=get_args(IssueType),
                             priorities=get_args(Priority))
MESSAGES = {
    "key": "Начните с латинской буквы. Допустимы 1–16 латинских букв и цифр.",
    "name": "Введите название проекта до 120 символов.",
    "goal": "Укажите цель до 2000 символов.",
    "methodology": "Выберите методологию из списка.",
    "title": "Введите название задачи до 200 символов.",
    "type": "Выберите тип из списка.",
    "priority": "Выберите приоритет из списка.",
    "description": "Укажите описание до 5000 символов.",
}


def render(request: Request, project_id: int | None = None, number: int | None = None,
           data=None, errors=None, status=200):
    service = ProjectService(request.app.state.settings.database_path)
    if project_id is None:
        context = service.overview()
        page = "projects"
    else:
        context = service.detail(project_id, number)
        page = "issue" if number is not None else "project"
    context.update(partial=is_partial(request), page=page,
                   csrf=request.app.state.csrf, values=data or {}, errors=errors or {})
    return templates.TemplateResponse(request=request, name=f"pages/{page}.html",
                                      context=context, status_code=status,
                                      headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


def created(request: Request, project_id: int, number: int | None = None):
    url = f"/projects/{project_id}"
    if number is not None:
        url += f"/issues/{number}"
    if not is_partial(request):
        return RedirectResponse(url, status_code=303)
    response = render(request, project_id, number)
    response.headers["HX-Push-Url"] = url
    return response


def field_errors(exc: ValidationError) -> dict:
    return {e["loc"][0]: MESSAGES.get(e["loc"][0], "Неизвестное поле формы.")
            for e in exc.errors()}


def identifier(value: str) -> int:
    if not (value.isascii() and value.isdecimal() and len(value) <= 19):
        raise NotFound
    result = int(value)
    if not 0 < result <= 2**63 - 1:
        raise NotFound
    return result


@router.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/projects", status_code=303)


@router.get("/projects", response_class=HTMLResponse)
def projects(request: Request):
    return render(request)


@router.get("/projects/{project_id}", response_class=HTMLResponse)
def project(request: Request, project_id: str):
    return render(request, identifier(project_id))


@router.get("/projects/{project_id}/issues/{number}", response_class=HTMLResponse)
def issue(request: Request, project_id: str, number: str):
    return render(request, identifier(project_id), identifier(number))


@router.post("/projects")
def create_project(request: Request, data: FormData):
    try:
        command = ProjectCreate.model_validate(data)
    except ValidationError as exc:
        return render(request, data=data, errors=field_errors(exc), status=422)
    try:
        result = ProjectService(request.app.state.settings.database_path).create(command)
    except DuplicateKey:
        return render(request, data=data, errors={"key": "Этот ключ уже занят."}, status=409)
    return created(request, result.id)


@router.post("/projects/{project_id}/issues")
def create_issue(request: Request, project_id: str, data: FormData):
    pid = identifier(project_id)
    try:
        command = IssueCreate.model_validate(data)
    except ValidationError as exc:
        return render(request, pid, data=data, errors=field_errors(exc), status=422)
    result = IssueService(request.app.state.settings.database_path).create(pid, command)
    return created(request, pid, result.number)


@router.post("/projects/{project_id}/issues/{number}/move")
def move_issue(request: Request, project_id: str, number: str, data: FormData):
    pid, num = identifier(project_id), identifier(number)
    try:
        command = IssueMove.model_validate(data)
        IssueService(request.app.state.settings.database_path).move(pid, num, command)
    except ValidationError:
        message = "Проверьте действие, версию задачи и причину блокировки (до 500 символов)."
        return render(request, pid, num, errors={"move": message}, status=422)
    except InvalidMove:
        message = "Недопустимый переход. Для блокировки укажите причину."
        return render(request, pid, num, errors={"move": message}, status=422)
    except StaleVersion:
        message = "Задача уже изменилась. Проверьте текущий статус и выберите действие заново."
        return render(request, pid, num, errors={"move": message}, status=409)
    return created(request, pid, num)


def duration(minutes: int | None) -> str:
    return "" if minutes is None else f"{minutes // 60}:{minutes % 60:02d}"


templates.env.filters["duration"] = duration


def backlog_filters(request: Request) -> dict:
    return {key: request.query_params[key] for key in ("q", "epic", "type", "priority")
            if request.query_params.get(key)}


def backlog_url(pid: int, filters: dict) -> str:
    return f"/projects/{pid}/backlog" + ("?" + urlencode(filters) if filters else "")


def render_backlog(request: Request, pid: int, edit=None, error="", status=200):
    context = ProjectService(request.app.state.settings.database_path).detail(pid)
    filters = backlog_filters(request)
    rows = context["issues"]
    epics = {row["id"]: row for row in rows if row["type"] == "Epic"}
    query = filters.get("q", "").strip().casefold()
    visible = [
        row for row in rows
        if query in f"{context['project']['key']}-{row['number']} {row['title']}".casefold()
        and all(row[key] == filters[key] for key in ("type", "priority") if key in filters)
        and ("epic" not in filters or str(row["epic_id"]) == filters["epic"])
    ]
    context.update(partial=is_partial(request), page="backlog", csrf=request.app.state.csrf,
                   filters=filters, epics=epics, visible=visible, edit=edit, error=error,
                   url=backlog_url(pid, filters), query=urlencode(filters))
    return templates.TemplateResponse(request=request, name="pages/backlog.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store",
                                                                   "Vary": "HX-Request"})


@router.get("/projects/{project_id}/backlog", response_class=HTMLResponse)
def backlog(request: Request, project_id: str):
    edit = request.query_params.get("edit")
    return render_backlog(request, identifier(project_id), identifier(edit) if edit else None)


@router.post("/projects/{project_id}/backlog/{number}")
def refine(request: Request, project_id: str, number: str, data: FormData):
    pid, num = identifier(project_id), identifier(number)
    try:
        command = BacklogEdit.model_validate(data)
        IssueService(request.app.state.settings.database_path).refine(pid, num, command)
    except (ValidationError, InvalidMove):
        return render_backlog(request, pid, num, "Проверьте позицию, эпик, приоритет и оценки. "
                              "Укажите время в часах и минутах, например 1:30.", 422)
    except StaleVersion:
        return render_backlog(request, pid, num, "Задача изменилась. Проверьте текущие значения.", 409)
    url = backlog_url(pid, backlog_filters(request))
    if not is_partial(request):
        return RedirectResponse(url, status_code=303)
    response = render_backlog(request, pid)
    response.headers["HX-Replace-Url"] = url
    return response
