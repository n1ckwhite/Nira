from collections import Counter
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from starlette.datastructures import QueryParams

from app.core.forms import FormData, is_partial
from app.modules.projects.routes import identifier, templates
from app.modules.projects.service import NotFound, StaleVersion

from .risks import InvalidOwner, RiskService

router = APIRouter(prefix="/projects/{project_id}/risks")
STRATEGIES = {"avoid": "Избежать", "mitigate": "Снизить", "transfer": "Передать", "accept": "Принять"}
STATUSES = {"open": "Открыт", "realised": "Реализовался", "closed": "Закрыт"}
SCORES = sorted({p * i for p in range(1, 6) for i in range(1, 6)})


def service(request):
    return RiskService(request.app.state.settings.database_path)


def render(request, pid, rid=None, new=False, status=200, error=None, draft=None):
    context = service(request).page(pid, rid)
    owners = {r["owner_id"]: r["owner"] for r in context["risks"]}
    query = request.query_params
    if status in (409, 422) and request.method == "POST" and is_partial(request) and not query:
        page_url, _, search = request.headers.get("HX-Current-URL", "").partition("#")[0].partition("?")
        if page_url == str(request.url_for("register", project_id=pid)):
            query = QueryParams(search)
    view = query.get("view", "register")
    choices = dict(owner=owners, status=STATUSES, score=SCORES, probability=range(1, 6), impact=range(1, 6))
    filters = {k: query[k] for k in choices if query.get(k)}
    if (view not in ("matrix", "register") or
            any(k not in {*choices, "view", "risk"} or len(query.getlist(k)) != 1 for k in query) or
            any(v not in map(str, choices[k]) for k, v in filters.items())):
        filters, view = {}, "register"
        if status == 200:
            status, error = 422, "Проверьте фильтры реестра."
    common = {k: v for k, v in filters.items() if k not in ("probability", "impact")}
    rows = [r for r in context["risks"] if all(str(r["owner_id" if k == "owner" else k]) == v
                                               for k, v in common.items())]
    cells = Counter((r["probability"], r["impact"]) for r in rows)
    rows = [r for r in rows if all(k not in filters or str(r[k]) == filters[k] for k in ("probability", "impact"))]
    context.update(partial=is_partial(request), page="risks", csrf=request.app.state.csrf,
                   strategies=STRATEGIES, statuses=STATUSES, owners=owners, scores=SCORES,
                   rows=rows, cells=cells, filters=filters, view=view, common=urlencode(common),
                   query=urlencode(dict(filters, view=view)), new=new, error=error,
                   values=draft if draft is not None else context["current"] or {})
    headers = {"Cache-Control": "no-store", "Vary": "HX-Request"}
    if status != 200:
        headers["HX-Push-Url"] = "false"
    return templates.TemplateResponse(request=request, name="pages/risks.html", context=context,
                                      status_code=status, headers=headers)


@router.get("")
def register(request: Request, project_id: str, risk: str = ""):
    rid = identifier(risk) if risk and risk != "new" else None
    return render(request, identifier(project_id), rid, risk == "new")


@router.post("")
def add(request: Request, project_id: str, data: FormData):
    return change(request, identifier(project_id), None, "add", data)


@router.post("/{risk_id}/{action}")
def update(request: Request, project_id: str, risk_id: str, action: str, data: FormData):
    if action not in ("edit", "realise", "close"):
        raise NotFound
    return change(request, identifier(project_id), identifier(risk_id), action, data)


def change(request, pid, rid, action, data):
    if request.query_params:
        return render(request, pid, status=422, error="Отправьте форму из реестра рисков.")
    risks = service(request)
    try:
        if action in ("add", "edit"):
            rid = risks.register_risk(pid, data, rid)
        elif action == "realise":
            risks.realise_risk(pid, rid, data)
        else:
            risks.close_risk(pid, rid, data)
    except ValidationError:
        return render(request, pid, rid, rid is None, 422,
                      "Проверьте обязательные поля, владельца и оценки от 1 до 5.",
                      data if action in ("add", "edit") else None)
    except InvalidOwner:
        return render(request, pid, rid, rid is None, 422, "Выберите участника команды проекта.", data)
    except StaleVersion:
        return render(request, pid, rid, status=409, error="Риск уже изменён. Показана актуальная версия.")
    if is_partial(request):
        response = render(request, pid, rid)
        response.headers["HX-Replace-Url"] = f"/projects/{pid}/risks"
        return response
    return RedirectResponse(f"/projects/{pid}/risks?risk={rid}#risk", status_code=303)
