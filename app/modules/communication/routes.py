from secrets import token_hex

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.forms import FormData, is_partial
from app.modules.projects.routes import identifier, templates
from app.modules.projects.service import NotFound, StaleVersion

from .service import INBOX_FILTERS, ConversationService

router = APIRouter()


def selection(request):
    params = request.query_params
    if len(params.multi_items()) != len(params):
        raise NotFound
    if params.get("filter", "all") not in INBOX_FILTERS:
        raise NotFound
    target = {k: identifier(v) for k, v in params.items() if k != "filter"}
    if target.keys() not in (set(), {"project", "employee"}, {"event"}):
        raise NotFound
    return target


def render(request, target, status=200, error=None, draft=""):
    filter_by = request.query_params.get("filter", "all")
    context = ConversationService(request.app.state.settings.database_path).inbox(**target, filter_by=filter_by)
    context.update(partial=is_partial(request), page="inbox", csrf=request.app.state.csrf,
                   command_id=token_hex(16), query=str(request.query_params), error=error, draft=draft)
    return templates.TemplateResponse(request=request, name="pages/inbox.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("/inbox", response_class=HTMLResponse)
def inbox(request: Request):
    return render(request, selection(request))


@router.post("/inbox/{action}")
def update(request: Request, action: str, data: FormData):
    target = selection(request)
    if not target or action not in ("send", "read"):
        raise NotFound
    service = ConversationService(request.app.state.settings.database_path)
    draft = ""
    try:
        if action == "send" and "employee" in target and data.keys() == {"body", "command_id"}:
            service.send(**target, **data)
        elif action == "read" and "employee" in target and data.keys() in (
                {"through"}, {"through", "body"}, {"through", "body", "command_id"}):
            draft = data.get("body", "")
            service.read(**target, through=identifier(data["through"]))
        elif action == "read" and "event" in target and not data:
            service.read_event(**target)
        else:
            raise ValueError
    except ValueError:
        error = "Проверьте форму. Сообщение должно содержать от 1 до 4000 символов." if action == "send" else "Проверьте отметку прочтения."
        return render(request, target, 422, error, data.get("body", ""))
    except StaleVersion:
        return render(request, target, 409, "Форма уже отправлена. Проверьте историю диалога.", data["body"])
    url = "/inbox?" + str(request.query_params)
    if not is_partial(request) and not draft:
        return RedirectResponse(url, status_code=303)
    response = render(request, target, draft=draft)
    response.headers["HX-Replace-Url"] = url
    return response
