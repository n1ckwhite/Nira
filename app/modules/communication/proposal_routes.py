from secrets import token_hex

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response

from app.core.forms import FormData, is_partial
from app.modules.projects.routes import identifier, templates
from app.modules.projects.service import NotFound, StaleVersion

from .proposals import ProposalService

router = APIRouter(prefix="/proposals")


def target(request):
    params = request.query_params
    if not params:
        return None
    if params.keys() != {"meeting"} or len(params.multi_items()) != 1:
        raise NotFound
    return identifier(params["meeting"])


def render(request, context, status=200, error=None):
    context.update(partial=is_partial(request), csrf=request.app.state.csrf, error=error,
                   page="meetings" if context.get("mid") else "projects",
                   external=request.app.state.llm.provider.name == "openrouter")
    return templates.TemplateResponse(request=request, name="pages/proposals.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


def redirect(request, rid):
    url = f"/proposals/{rid}"
    if is_partial(request):
        return Response(headers={"HX-Redirect": url})
    return RedirectResponse(url, status_code=303)


def generation_form(request, mid, status=200, error=None, brief=""):
    try:
        context = ProposalService(request.app.state.llm).history(mid)
    except StaleVersion:
        return render(request, dict(mid=mid), 409, "Поручение доступно только для закрытой встречи.")
    return render(request, dict(context, mid=mid, request_id=token_hex(16), brief=brief), status, error)


@router.get("")
def generator(request: Request):
    return generation_form(request, target(request))


@router.post("")
def generate(request: Request, data: FormData):
    mid = target(request)
    service = ProposalService(request.app.state.llm)
    try:
        if data.keys() != ({"request_id"} if mid else {"request_id", "brief"}):
            raise ValueError
        service.generate(data["request_id"], data.get("brief", ""), mid)
    except StaleVersion:
        return render(request, dict(mid=mid), 409, "Данные изменились или ключ проекта занят. Запросите новый вариант.")
    except ValueError:
        return generation_form(request, mid, 422,
                               "Не удалось получить допустимый вариант. Проверьте данные и повторите запрос.",
                               data.get("brief", ""))
    return redirect(request, data["request_id"])


@router.get("/{rid}")
def preview(request: Request, rid: str):
    context = ProposalService(request.app.state.llm).preview(rid)
    return render(request, dict(context, mid=context["proposal"]["meeting_id"]))


@router.post("/{rid}/{action}")
def decide(request: Request, rid: str, action: str, data: FormData):
    service = ProposalService(request.app.state.llm)
    try:
        if data:
            raise ValueError
        service.decide(rid, action)
    except (StaleVersion, ValueError) as exc:
        context = service.preview(rid)
        return render(request, dict(context, mid=context["proposal"]["meeting_id"]),
                      409 if isinstance(exc, StaleVersion) else 422, "Проверьте актуальность предложения и форму.")
    return redirect(request, rid)
