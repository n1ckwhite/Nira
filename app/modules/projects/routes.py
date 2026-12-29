import secrets
from pathlib import Path
from typing import Annotated, get_args
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from .schemas import IssueCreate, IssueType, Methodology, Priority, ProjectCreate
from .service import DuplicateKey, IssueService, NotFound, ProjectService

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


async def protected_form(request: Request) -> dict[str, str]:
    origin = request.headers.get("origin")
    if origin is not None and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Недопустимый источник запроса")
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise HTTPException(415, "Ожидается HTML-форма")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 65536:
            raise HTTPException(413, "Слишком большая форма")
        body.extend(chunk)
    try:
        pairs = parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=16, errors="strict")
    except ValueError:
        raise HTTPException(422, "Некорректная форма") from None
    data = dict(pairs)
    if len(data) != len(pairs):
        raise HTTPException(422, "Повторяющиеся поля")
    if not secrets.compare_digest(data.pop("csrf", "").encode(), request.app.state.csrf.encode()):
        raise HTTPException(403, "Обновите страницу и повторите отправку")
    return data


FormData = Annotated[dict[str, str], Depends(protected_form)]


def render(request: Request, project_id: int | None = None, number: int | None = None,
           data=None, errors=None, status=200):
    service = ProjectService(request.app.state.settings.database_path)
    if project_id is None:
        context = {"projects": service.list()}
        page = "projects"
    else:
        context = service.detail(project_id, number)
        page = "issue" if number is not None else "project"
    context.update(csrf=request.app.state.csrf, values=data or {}, errors=errors or {})
    return templates.TemplateResponse(request=request, name=f"pages/{page}.html",
                                      context=context, status_code=status,
                                      headers={"Cache-Control": "no-store"})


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
    return RedirectResponse(f"/projects/{result.id}", status_code=303)


@router.post("/projects/{project_id}/issues")
def create_issue(request: Request, project_id: str, data: FormData):
    pid = identifier(project_id)
    try:
        command = IssueCreate.model_validate(data)
    except ValidationError as exc:
        return render(request, pid, data=data, errors=field_errors(exc), status=422)
    result = IssueService(request.app.state.settings.database_path).create(pid, command)
    return RedirectResponse(f"/projects/{pid}/issues/{result.number}", status_code=303)
