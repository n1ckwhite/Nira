from pathlib import Path
from secrets import token_hex
from typing import get_args
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.core.forms import FormData, is_partial
from app.modules.company.capacity import CapacityError
from app.modules.company.service import CompanyService, InvalidMembership, KINDS
from app.modules.metrics.reports import report_context
from app.modules.planning.domain import InvalidDependency, InvalidPackage
from app.modules.planning.service import PlanningService
from app.modules.simulation.service import InvalidScenario, ScenarioService, SimulationService

from .repository import WORKSPACE
from .schemas import (
    BacklogEdit, BoardMove, CARDS, IssueComment, IssueCreate, IssueDetails, IssueMove,
    IssueType, Methodology, PokerCard, Priority, ProjectCreate, RequirementKind, ScrumRules, ServiceClass, SprintMember,
    SprintPlan, Versioned, WipLimit, WorkPlan,
)
from .service import (
    CommentConflict, DuplicateKey, InvalidMove, IssueService, MissingConfirmation, NotFound, PhaseService, ProjectService, PullConflict, RequirementService,
    ScrumService, SprintService, StaleVersion, WipFull,
)

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[2] / "templates")
templates.env.globals.update(comment_id=lambda: token_hex(16), methodologies=get_args(Methodology), types=get_args(IssueType),
                             priorities=get_args(Priority), service_classes=get_args(ServiceClass))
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
           data=None, errors=None, status=200, *, day_error=None, preserve_draft=False):
    service = ProjectService(request.app.state.settings.database_path)
    if project_id is None:
        context = service.overview()
        context.update(advance_id=token_hex(16), day_error=day_error, preserve_draft=preserve_draft)
        page = "projects"
    else:
        context = service.detail(project_id, number)
        page = "issue" if number is not None else "project"
    drawer = request.query_params.get("drawer")
    if number is not None and is_partial(request) and drawer in ("board", "backlog"):
        return render_list(request, project_id, drawer, status=status, drawer=context["issues"][0],
                           values=data, errors=errors)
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
    if request.query_params.get("drawer") not in ("board", "backlog"):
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


@router.get("/", response_class=HTMLResponse)
def home(request: Request):
    return render_home(request)


def render_home(request, status=200, message=None):
    context = SimulationService(request.app.state.settings.database_path).home()
    if context is None:
        if not is_partial(request):
            return RedirectResponse("/projects", status_code=303, headers={"Vary": "HX-Request"})
        response = render(request, status=status, day_error=message)
        response.headers["HX-Replace-Url"] = "/projects"
        return response
    context.update(partial=is_partial(request), page="home", csrf=request.app.state.csrf,
                   advance_id=token_hex(16), day_error=message)
    return templates.TemplateResponse(request=request, name="pages/home.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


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
    return submit_move(request, identifier(project_id), identifier(number), data, board=False)


@router.post("/projects/{project_id}/board/issues/{number}/move")
def board_move(request: Request, project_id: str, number: str, data: FormData):
    return submit_move(request, identifier(project_id), identifier(number), data, board=True)


def submit_move(request: Request, pid: int, num: int, data: dict, *, board: bool):
    try:
        command = (BoardMove if board else IssueMove).model_validate(data)
        IssueService(request.app.state.settings.database_path).move(pid, num, command)
    except ValidationError:
        message = "Проверьте действие, позицию, версию задачи и причину блокировки (до 500 символов)."
        status = 422
    except MissingConfirmation:
        message = "Подтвердите выполнение DoD в форме смены статуса перед переходом в Done."
        status = 422
    except InvalidMove:
        message = ("Недопустимый переход или позиция. Проверьте доступные действия и порядок задач."
                   if board else "Недопустимый переход. Для блокировки укажите причину.")
        status = 422
    except StaleVersion:
        message = "Задача уже изменилась. Проверьте текущий статус и выберите действие заново."
        status = 409
    except PullConflict as exc:
        message = f"Сначала возьмите {exc} из To Do. Очередь учитывает весь проект."
        status = 409
    except WipFull as exc:
        name, limit = exc.args
        message = f"Достигнут лимит WIP в колонке «{name}» ({limit}). Освободите место перед переносом."
        status = 409
    else:
        return refreshed(request, pid, "board", focus=num) if board else created(request, pid, num)
    if board:
        return render_list(request, pid, "board", error=message, status=status)
    return render(request, pid, num, errors={"move": message}, status=status)


def duration(minutes: int | None) -> str:
    return "" if minutes is None else f"{minutes // 60}:{minutes % 60:02d}"


templates.env.filters["duration"] = duration


def list_filters(request: Request, page: str) -> dict:
    keys = ("q", "epic", "type", "priority", "status", "assignee")
    if page == "board":
        keys += ("blocked",)
    return {key: request.query_params[key] for key in keys
            if request.query_params.get(key)}


def list_url(pid: int, page: str, filters: dict) -> str:
    return f"/projects/{pid}/{page}" + ("?" + urlencode(filters) if filters else "")


def render_list(request: Request, pid: int, page: str, edit=None, error="", status=200, focus=None,
                drawer=None, values=None, errors=None):
    service = ProjectService(request.app.state.settings.database_path)
    context = service.detail(pid, board=page == "board", listing=True)
    filters = list_filters(request, page)
    rows = context["issues"]
    epics = {row["id"]: row for row in rows if row["type"] == "Epic"}
    query = filters.get("q", "").strip().casefold()
    visible = [
        row for row in rows
        if query in f"{context['project']['key']}-{row['number']} {row['title']}".casefold()
        and all(row[key] == filters[key] for key in ("type", "priority") if key in filters)
        and ("status" not in filters or row["code"] == filters["status"])
        and ("assignee" not in filters or row["assignment"] == filters["assignee"])
        and ("epic" not in filters or str(row["epic_id"]) == filters["epic"])
        and (filters.get("blocked") != "1" or row["reason"])
    ]
    if page == "board":
        lanes = {lane["id"]: lane for lane in context["lanes"]}
        for row in visible:
            lanes[row["state_id"]]["cards"].append(row)
    context.update(partial=is_partial(request), page=page, csrf=request.app.state.csrf,
                   drawer=drawer, values=values or {}, errors=errors or {},
                   filters=filters, epics=epics, visible=visible, edit=edit, error=error, focus=focus,
                   shared_query=urlencode(list_filters(request, "backlog")),
                   url=list_url(pid, page, filters), query=urlencode(filters))
    return templates.TemplateResponse(request=request, name=f"pages/{page}.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store",
                                                                   "Vary": "HX-Request"})


def open_list(request: Request, pid: int, page: str):
    # Project selection changes the canonical path only on GET, never a mutation target.
    selected = request.query_params.get("project")
    if selected is not None:
        target = identifier(selected)
        filters = list_filters(request, page)
        if target != pid:
            filters.pop("epic", None)
        return RedirectResponse(list_url(target, page, filters), status_code=303)
    edit = request.query_params.get("edit") if page == "backlog" else None
    response = render_list(request, pid, page, identifier(edit) if edit else None)
    if is_partial(request) and not edit:
        response.headers["HX-Push-Url"] = list_url(pid, page, list_filters(request, page))
    return response


@router.get("/projects/{project_id}/backlog", response_class=HTMLResponse)
def backlog(request: Request, project_id: str):
    return open_list(request, identifier(project_id), "backlog")


@router.post("/projects/{project_id}/backlog/{number}")
def refine(request: Request, project_id: str, number: str, data: FormData):
    pid, num = identifier(project_id), identifier(number)
    try:
        command = BacklogEdit.model_validate(data)
        IssueService(request.app.state.settings.database_path).refine(pid, num, command)
    except (ValidationError, InvalidMove):
        return render_list(request, pid, "backlog", num, "Проверьте позицию, эпик, приоритет и оценки. "
                              "Укажите время в часах и минутах, например 1:30.", 422)
    except StaleVersion:
        return render_list(request, pid, "backlog", num, "Задача изменилась. Проверьте текущие значения.", 409)
    return refreshed(request, pid, "backlog")


def refreshed(request: Request, pid: int, page: str, *, focus: int | str | None = None):
    url = list_url(pid, page, list_filters(request, page))
    if not is_partial(request):
        return RedirectResponse(url, status_code=303)
    response = render_list(request, pid, page, focus=focus)
    response.headers["HX-Replace-Url"] = url
    return response


@router.get("/projects/{project_id}/board", response_class=HTMLResponse)
def board(request: Request, project_id: str):
    return open_list(request, identifier(project_id), "board")


@router.post("/projects/{project_id}/board/limits/{code}")
def board_limit(request: Request, project_id: str, code: str, data: FormData):
    pid = identifier(project_id)
    try:
        command = WipLimit.model_validate(data)
        ProjectService(request.app.state.settings.database_path).change_limit(pid, code, command)
    except (ValidationError, InvalidMove):
        return render_list(request, pid, "board", error="Для активной колонки укажите целое число "
                           "от 1 или оставьте поле пустым.", status=422)
    except StaleVersion:
        return render_list(request, pid, "board", error="Настройки изменились. Проверьте лимиты.", status=409)
    return refreshed(request, pid, "board", focus=code)


@router.post("/projects/{project_id}/issues/{number}/work")
def plan_work(request: Request, project_id: str, number: str, data: FormData):
    pid, num = identifier(project_id), identifier(number)
    try:
        command = WorkPlan.model_validate(data)
        IssueService(request.app.state.settings.database_path).plan_work(pid, num, command)
    except (ValidationError, InvalidMove):
        return render(request, pid, num, data=data, status=422, errors={
            "work": "Проверьте минуты и роли. Разработчик и ревьюер должны быть разными участниками проекта. "
                    "Ревьюер не может проверять свою работу в текущем цикле. Оценка начатого этапа фиксирована."})
    except StaleVersion:
        return render(request, pid, num, errors={"work": "Задача изменилась. Показаны актуальные данные."},
                      status=409)
    return created(request, pid, num)


@router.post("/projects/{project_id}/issues/{number}/details")
def edit_details(request: Request, project_id: str, number: str, data: FormData):
    pid, num = identifier(project_id), identifier(number)
    try:
        command = IssueDetails.model_validate(data)
        IssueService(request.app.state.settings.database_path).edit_details(pid, num, command)
    except ValidationError:
        message = "Проверьте название, длину полей, даты и номера зависимостей."
    except InvalidMove:
        message = "Проверьте порядок дат и связи. Допустимы только задачи проекта без циклов."
    except StaleVersion:
        return render(request, pid, num, errors={"details": "Задача уже изменилась. Показаны актуальные данные."},
                      status=409)
    else:
        return created(request, pid, num)
    return render(request, pid, num, data=data, errors={"details": message}, status=422)


@router.post("/projects/{project_id}/issues/{number}/comments")
def comment(request: Request, project_id: str, number: str, data: FormData):
    pid, num = identifier(project_id), identifier(number)
    path = request.app.state.settings.database_path
    errors = {}
    status = 200
    try:
        IssueService(path).comment(pid, num, IssueComment.model_validate(data))
    except ValidationError:
        errors["comment"] = "Введите комментарий от 1 до 4000 символов и проверьте данные формы."
        status = 422
    except CommentConflict:
        errors["comment"] = "Этот запрос уже выполнен. Проверьте историю перед повторной отправкой."
        status = 409
    if not is_partial(request):
        if errors:
            return render(request, pid, num, data=data, errors=errors, status=status)
        return RedirectResponse(f"/projects/{pid}/issues/{num}#comments", status_code=303)
    context = ProjectService(path).detail(pid, num)
    context.update(issue=context["issues"][0], csrf=request.app.state.csrf, errors=errors, values=data)
    return templates.TemplateResponse(request=request, name="components/comments.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store",
                                                                   "Vary": "HX-Request"})


def planning_page(request, pid, status=200, error=None, values=None):
    service = SprintService(request.app.state.settings.database_path)
    context = service.planning(pid)
    context.update(partial=is_partial(request), page="sprints", csrf=request.app.state.csrf,
                   error=error, values=values or {}, errors={})
    return templates.TemplateResponse(request=request, name="pages/sprints.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/projects/{project_id}/sprints", response_class=HTMLResponse)
def planning(request: Request, project_id: str):
    return planning_page(request, identifier(project_id))


@router.post("/projects/{project_id}/sprints")
@router.post("/projects/{project_id}/sprints/{sprint_id}/{action}")
def sprint_command(request: Request, project_id: str, data: FormData,
                   sprint_id: str | None = None, action: str | None = None):
    pid = identifier(project_id)
    service = SprintService(request.app.state.settings.database_path)
    try:
        if "sprint_id" not in request.path_params:
            service.plan(pid, SprintPlan(**data))
        else:
            sid = identifier(sprint_id)
            if action in ("add", "remove"):
                service.change_scope(pid, sid, SprintMember(**data), add=action == "add")
            elif action == "start":
                service.start(pid, sid, Versioned(**data))
            elif action == "close":
                service.close(pid, sid, Versioned(**data))
            else:
                raise NotFound
    except MissingConfirmation:
        return planning_page(request, pid, 422, "Подтвердите DoR перед добавлением задачи.")
    except StaleVersion:
        return planning_page(request, pid, 409, "Данные изменились. Проверьте состав и повторите действие.")
    except (ValidationError, InvalidMove):
        error = "Проверьте цель и даты. Начало не раньше виртуальной даты, окончание позже начала."
        if action:
            error = "Проверьте состав, статус и даты спринта. В проекте может идти только один спринт."
        return planning_page(request, pid, 422, error, data)
    if is_partial(request):
        return planning_page(request, pid)
    return RedirectResponse(f"/projects/{pid}/sprints", status_code=303)


@router.post("/projects/{project_id}/sprints/rules")
def configure_scrum(request: Request, project_id: str, data: FormData):
    pid = identifier(project_id)
    try:
        ScrumService(request.app.state.settings.database_path).configure(pid, ScrumRules(**data))
    except ValidationError:
        return planning_page(request, pid, 422, "Заполните Product Goal и DoD. До 2000 символов в каждом поле.", data)
    except StaleVersion:
        return planning_page(request, pid, 409, "Правила изменились. Проверьте текущую версию.")
    if is_partial(request):
        return planning_page(request, pid)
    return RedirectResponse(f"/projects/{pid}/sprints", status_code=303)


def poker_page(request, pid, number, status=200, error=None):
    context = ScrumService(request.app.state.settings.database_path).poker(pid, number)
    context.update(partial=is_partial(request), page="poker", csrf=request.app.state.csrf,
                   error=error, cards=CARDS)
    return templates.TemplateResponse(request=request, name="pages/poker.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/projects/{project_id}/issues/{number}/poker", response_class=HTMLResponse)
def poker(request: Request, project_id: str, number: str):
    return poker_page(request, identifier(project_id), identifier(number))


@router.post("/projects/{project_id}/issues/{number}/poker/{action}")
def poker_action(request: Request, project_id: str, number: str, action: str, data: FormData):
    pid, num = identifier(project_id), identifier(number)
    if action not in ("vote", "agree"):
        raise NotFound
    try:
        service = ScrumService(request.app.state.settings.database_path)
        service.estimate(pid, num, PokerCard(**data), agree=action == "agree")
    except ValidationError:
        return poker_page(request, pid, num, 422, "Выберите карту и проверьте число участников.")
    except InvalidMove:
        return poker_page(request, pid, num, 422, "Действие недоступно. Проверьте статус задачи и этап голосования.")
    except StaleVersion:
        return poker_page(request, pid, num, 409, "Задача или раунд изменились. Проверьте данные.")
    if is_partial(request):
        return poker_page(request, pid, num)
    return RedirectResponse(f"/projects/{pid}/issues/{num}/poker", status_code=303)


def phase_page(request, pid, status=200, error=None, values=None):
    context = PhaseService(request.app.state.settings.database_path).planning(pid)
    context.update(partial=is_partial(request), page="phases", csrf=request.app.state.csrf,
                   error=error, values=values or {}, errors={})
    return templates.TemplateResponse(request=request, name="pages/phases.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/projects/{project_id}/phases", response_class=HTMLResponse)
def phases(request: Request, project_id: str):
    return phase_page(request, identifier(project_id))


@router.post("/projects/{project_id}/phases/{action}")
def phase_command(request: Request, project_id: str, action: str, data: FormData):
    pid = identifier(project_id)
    try:
        PhaseService(request.app.state.settings.database_path).apply(pid, action, data)
    except StaleVersion:
        return phase_page(request, pid, 409, "План изменился. Проверьте актуальные сроки и решения.")
    except ValidationError:
        return phase_page(request, pid, 422, "Проверьте обязательные поля, длину текста и дату.", data)
    except InvalidMove:
        return phase_page(request, pid, 422, "Проверьте этап согласования и порядок фаз. Новый срок должен "
                          "отличаться от текущего, быть не раньше виртуальной даты и учитывать соседние вехи.", data)
    if is_partial(request):
        return phase_page(request, pid)
    return RedirectResponse(f"/projects/{pid}/phases", status_code=303)


def requirements_page(request, pid, status=200, error=None, values=None):
    context = RequirementService(request.app.state.settings.database_path).planning(pid)
    context.update(partial=is_partial(request), page="requirements", csrf=request.app.state.csrf,
                   error=error, values=values or {}, errors={}, kinds=get_args(RequirementKind))
    return templates.TemplateResponse(request=request, name="pages/requirements.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/projects/{project_id}/requirements", response_class=HTMLResponse)
def requirements(request: Request, project_id: str):
    return requirements_page(request, identifier(project_id))


@router.post("/projects/{project_id}/requirements/{action}")
def requirement_command(request: Request, project_id: str, action: str, data: FormData):
    pid = identifier(project_id)
    try:
        RequirementService(request.app.state.settings.database_path).apply(pid, action, data)
    except StaleVersion:
        return requirements_page(request, pid, 409, "План изменился. Проверьте текущую версию.")
    except ValidationError:
        return requirements_page(request, pid, 422, "Проверьте обязательные поля, длину текста и дату.", data)
    except InvalidMove:
        error = {"goal": "Срок не может быть раньше виртуальной даты.",
                 "approve": "Версия уже утверждена."}.get(action, "Укажите ключи задач проекта без повторов.")
        return requirements_page(request, pid, 422, error, data)
    if is_partial(request):
        return requirements_page(request, pid)
    return RedirectResponse(f"/projects/{pid}/requirements", status_code=303)


def wbs_page(request, pid, selected=None, status=200, error=None, values=None):
    context = PlanningService(request.app.state.settings.database_path).planning(pid, selected)
    if values and "node_id" in values:
        retry = next((n for n in context["ordered"] if str(n["id"]) == values["node_id"]), None)
        if retry:
            context["current"] = retry
        else:
            values = {}
    if status == 409:
        values = {}
    context.update(partial=is_partial(request), page="wbs", csrf=request.app.state.csrf,
                   error=error, values=values or {}, errors={})
    return templates.TemplateResponse(request=request, name="pages/wbs.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/projects/{project_id}/wbs", response_class=HTMLResponse)
def wbs(request: Request, project_id: str, node: str | None = None):
    return wbs_page(request, identifier(project_id), identifier(node) if node is not None else None)


@router.post("/projects/{project_id}/wbs/{action}")
def wbs_command(request: Request, project_id: str, action: str, data: FormData):
    pid = identifier(project_id)
    try:
        # For add, node_id identifies the open panel, not the new package or its parent.
        command = {k: v for k, v in data.items() if k != "node_id"} if action == "add" else data
        selected = PlanningService(request.app.state.settings.database_path).apply(pid, action, command)
    except StaleVersion:
        return wbs_page(request, pid, status=409, values=data, error="План изменился. Проверьте текущую версию.")
    except (ValidationError, InvalidPackage) as exc:
        error = str(exc) if isinstance(exc, InvalidPackage) else "Проверьте название и целые значения полей."
        return wbs_page(request, pid, status=422, error=error, values=dict(data, action=action))
    url = f"/projects/{pid}/wbs?node={selected}"
    if is_partial(request):
        response = wbs_page(request, pid, selected)
        response.headers["HX-Replace-Url"] = url
        return response
    return RedirectResponse(url, status_code=303)


def cpm_page(request, pid, status=200, error=None, values=None):
    context = PlanningService(request.app.state.settings.database_path).schedule(pid)
    context.update(partial=is_partial(request), page="cpm", csrf=request.app.state.csrf,
                   error=error, values=values or {}, errors={})
    return templates.TemplateResponse(request=request, name="pages/cpm.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/projects/{project_id}/cpm", response_class=HTMLResponse)
def cpm(request: Request, project_id: str):
    return cpm_page(request, identifier(project_id))


@router.post("/projects/{project_id}/cpm/{action}")
def cpm_command(request: Request, project_id: str, action: str, data: FormData):
    pid = identifier(project_id)
    service = PlanningService(request.app.state.settings.database_path)
    try:
        if action == "link":
            service.link_dependency(pid, data)
        else:
            service.change_schedule(pid, action, data)
    except StaleVersion:
        return cpm_page(request, pid, 409, "План изменился. Проверьте текущую версию.")
    except (ValidationError, InvalidDependency) as exc:
        error = str(exc) if isinstance(exc, InvalidDependency) else "Выберите задачи и укажите целые неотрицательные дни."
        return cpm_page(request, pid, 422, error, data)
    if is_partial(request):
        return cpm_page(request, pid)
    return RedirectResponse(f"/projects/{pid}/cpm", status_code=303)


@router.get("/projects/{project_id}/reports", response_class=HTMLResponse)
def reports(request: Request, project_id: str, sprint: str = ""):
    context = report_context(request.app.state.settings.database_path, identifier(project_id),
                             identifier(sprint) if sprint else None, request.query_params)
    context.update(partial=is_partial(request), page="reports")
    headers = {"Cache-Control": "no-store", "Vary": "HX-Request"}
    if context.get("error"):
        headers["HX-Push-Url"] = "false"
    return templates.TemplateResponse(request=request, name="pages/reports.html", context=context,
                                      status_code=422 if context.get("error") else 200, headers=headers)


def gantt_page(request, pid, revision=None, status=200, error=None):
    context = PlanningService(request.app.state.settings.database_path).gantt(pid, revision)
    context.update(partial=is_partial(request), page="gantt", csrf=request.app.state.csrf,
                   error=error, errors={})
    headers = {"Cache-Control": "no-store", "Vary": "HX-Request"}
    if error and context["partial"]:
        query = f"?revision={revision}" if revision is not None else ""
        headers["HX-Replace-Url"] = f"/projects/{pid}/gantt{query}"
    return templates.TemplateResponse(request=request, name="pages/gantt.html", context=context,
                                      status_code=status, headers=headers)


@router.get("/projects/{project_id}/gantt", response_class=HTMLResponse)
def gantt(request: Request, project_id: str, revision: str | None = None):
    return gantt_page(request, identifier(project_id), identifier(revision) if revision is not None else None)


@router.post("/projects/{project_id}/gantt/baseline")
def gantt_baseline(request: Request, project_id: str, data: FormData, revision: str | None = None):
    pid = identifier(project_id)
    selected = identifier(revision) if revision is not None else None
    try:
        revision = PlanningService(request.app.state.settings.database_path).capture_baseline(pid, data, selected)
    except StaleVersion:
        return gantt_page(request, pid, selected, status=409, error="План изменился. Проверьте текущую версию.")
    except (ValidationError, InvalidDependency) as exc:
        error = str(exc) if isinstance(exc, InvalidDependency) else "Проверьте версию плана."
        return gantt_page(request, pid, selected, status=422, error=error)
    url = f"/projects/{pid}/gantt?revision={revision}"
    if is_partial(request):
        response = gantt_page(request, pid, revision)
        response.headers["HX-Replace-Url"] = url
        return response
    return RedirectResponse(url, status_code=303)


def team_page(request, pid, scope, role, employee=None, status=200, error=None, values=None, action=None, created=None):
    service = CompanyService(request.app.state.settings.database_path)
    eid = identifier(employee) if employee not in (None, "new") else None
    context = service.team(pid, scope, role, eid)
    context["conflict"] = status == 409 and eid is not None
    context["added"] = next((p for p in context["people"]
                             if p["id"] == created and pid in p["projects"]), None)
    query = urlencode({"scope": scope, "role": role})
    context.update(partial=is_partial(request), page="team", csrf=request.app.state.csrf, query=query,
                   error=error, errors={}, action=action, values=values or {}, employee=employee)
    return templates.TemplateResponse(request=request, name="pages/team.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/projects/{project_id}/team", response_class=HTMLResponse)
def team(request: Request, project_id: str, scope: str = "project", role: str = "", employee: str | None = None,
         created: str | None = None):
    return team_page(request, identifier(project_id), scope, role, employee, created=identifier(created) if created else None)


@router.post("/projects/{project_id}/team/{action}")
def team_command(request: Request, project_id: str, action: str, data: FormData,
                 scope: str = "project", role: str = ""):
    pid = identifier(project_id)
    service = CompanyService(request.app.state.settings.database_path)
    service.validate_filters(scope, role)
    employee = data.get("employee_id") if action == "edit" else None
    if action == "create":
        employee = "new"
    try:
        result = service.apply(pid, action, data)
    except InvalidMembership as exc:
        return team_page(request, pid, scope, role, status=422, error=str(exc))
    except StaleVersion:
        return team_page(request, pid, scope, role, employee, 409, "Компания изменилась. Проверьте текущие данные.",
                         data if action in ("create", "edit") else None)
    except ValidationError as exc:
        labels = {"name": "название или имя", "role": "роль", "seniority": "уровень", "persona": "характер",
                  "skills": "компетенции", "rate": "ставку", "productivity": "продуктивность",
                  "morale": "настрой", "fatigue": "коэффициент усталости", "expected_version": "версию"}
        invalid = [e["loc"][0] for e in exc.errors()]
        fields = dict.fromkeys(labels.get(field, "поля формы") for field in invalid)
        if "employee_id" in invalid:
            employee = None
        if "expected_version" in invalid:
            data.pop("expected_version", None)
        return team_page(request, pid, scope, role, employee, 422, "Проверьте " + ", ".join(fields) + ".", data, action)
    created = result["employee_id"] if action == "create" else None
    if created and role != data["role"]:
        role = ""
    url = f"/projects/{pid}/team?" + urlencode({"scope": scope, "role": role})
    if is_partial(request):
        response = team_page(request, pid, scope, role, created=created)
        response.headers["HX-Replace-Url"] = url
        return response
    if created:
        url += f"&created={created}"
    return RedirectResponse(url, status_code=303)


def calendar_page(request, pid, day, view, employee, event, status=200, error=None, kind=None, values=None):
    service = CompanyService(request.app.state.settings.database_path)
    context = service.calendar(pid, day, view)
    if event:
        if event not in KINDS or event == "workday":
            raise NotFound
        for item in context["agenda"]:
            item["events"] = [entry for entry in item["events"] if entry["kind"] == event]
    people = context["people"]
    person = next((p for p in people if p["id"] == employee), None)
    if employee is not None and not person and status == 200:
        raise NotFound
    if employee is not None and not person and kind != "workday":
        values = None
        kind = None
    context.update(partial=is_partial(request), page="calendar", event=event, csrf=request.app.state.csrf,
                   current=person or next(iter(people), None), error=error, operation=kind,
                   values=values or {}, errors={})
    return templates.TemplateResponse(request=request, name="pages/calendar.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/projects/{project_id}/calendar", response_class=HTMLResponse)
def calendar(request: Request, project_id: str, day: str | None = None, view: str = "week",
             employee: str | None = None, event: str = ""):
    return calendar_page(request, identifier(project_id), day, view, identifier(employee) if employee else None, event)


@router.post("/projects/{project_id}/calendar/{kind}")
def calendar_change(request: Request, project_id: str, kind: str, data: FormData, day: str,
                    view: str = "week", employee: str | None = None, event: str = ""):
    if view not in ("week", "month") or (event and (event not in KINDS or event == "workday")):
        raise NotFound
    pid = identifier(project_id)
    eid = identifier(employee) if employee else None
    service = CompanyService(request.app.state.settings.database_path)
    try:
        service.schedule(pid, day, eid, kind, data)
    except StaleVersion:
        data.pop("expected_version", None)
        return calendar_page(request, pid, day, view, eid, event, 409,
                             "Компания изменилась. Проверьте расписание перед повторным сохранением.", kind, data)
    except (CapacityError, ValidationError) as exc:
        error = str(exc) if isinstance(exc, CapacityError) else "Проверьте минуты, время, дату и версию формы."
        return calendar_page(request, pid, day, view, eid, event, 422, error, kind, data)
    url = f"/projects/{pid}/calendar?day={day}&view={view}"
    if event:
        url += f"&event={event}"
    if eid:
        url += f"&employee={eid}"
    if is_partial(request):
        response = calendar_page(request, pid, day, view, eid, event)
        response.headers["HX-Replace-Url"] = url
        return response
    return RedirectResponse(url, status_code=303)


def scenario_page(request, status=200, error=None):
    try:
        context = ScenarioService(request.app.state.settings.database_path).preview()
    except InvalidScenario:
        context = {}
        status, error = 422, "Не удалось прочитать сценарий SaaS. Проверьте файл и версию схемы."
    context.update(partial=is_partial(request), page="projects", csrf=request.app.state.csrf, error=error)
    return templates.TemplateResponse(request=request, name="pages/scenario.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/scenarios/saas", response_class=HTMLResponse)
def preview_saas(request: Request):
    return scenario_page(request)


@router.post("/scenarios/saas")
def start_saas(request: Request, data: FormData):
    try:
        pid = ScenarioService(request.app.state.settings.database_path).instantiate(data)
    except StaleVersion:
        return scenario_page(request, 409, "Данные изменились. Проверьте обновлённый сценарий.")
    except InvalidScenario:
        return scenario_page(request, 422, "Проверьте форму подтверждения.")
    return created(request, pid)


def simulation_response(request, draft, status=200, message=None):
    on_home = request.query_params.get("home") == "1"
    partial = is_partial(request)
    if status == 200 and not partial and not draft:
        return RedirectResponse("/" if on_home else "/projects", status_code=303)
    if on_home:
        return render_home(request, status, message)
    return render(request, data=draft, status=status, day_error=message, preserve_draft=partial)


@router.post("/simulation/advance")
def advance_day(request: Request, data: FormData):
    draft = {}
    if data.keys() == {"advance", *ProjectCreate.model_fields}:
        # Without JS the second submit button carries the day and key together.
        day, _, key = data["advance"].partition(":")
        draft = {field: data[field] for field in ProjectCreate.model_fields}
        data = {"expected_day": day, "command_id": key}

    if data.keys() != {"expected_day", "command_id"}:
        return simulation_response(request, draft, 422, "Проверьте форму перехода.")
    try:
        SimulationService(request.app.state.settings.database_path).advance(
            WORKSPACE, data["expected_day"], data["command_id"])
    except StaleVersion:
        return simulation_response(request, draft, 409, "День уже закрыт или команда устарела. Проверьте дату.")
    except ValueError:
        return simulation_response(request, draft, 422, "Не удалось закрыть день. Проверьте дату и календарь.")
    return simulation_response(request, draft)


@router.post("/simulation/events/{event_id}/resolve")
def resolve_event(request: Request, event_id: str, data: FormData):
    draft = {}
    if data.keys() == {"decision", *ProjectCreate.model_fields}:
        day, _, answer = data["decision"].partition(":")
        draft = {field: data[field] for field in ProjectCreate.model_fields}
        data = {"expected_day": day, "answer": answer}

    try:
        if data.keys() != {"answer", "expected_day"}:
            raise ValueError
        SimulationService(request.app.state.settings.database_path).resolve(
            identifier(event_id), data["answer"], data["expected_day"])
    except StaleVersion:
        return simulation_response(request, draft, 409, "День или решение изменились. Проверьте события.")
    except ValueError:
        return simulation_response(request, draft, 422, "Проверьте выбранное действие.")
    return simulation_response(request, draft)
