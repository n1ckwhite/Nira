from secrets import token_hex

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.forms import FormData, is_partial
from app.modules.projects.routes import identifier, templates
from app.modules.projects.service import NotFound, StaleVersion

from .replies import ReplyService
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


def render(request, target, status=200, error=None, draft="", preserve_draft=False):
    filter_by = request.query_params.get("filter", "all")
    context = ConversationService(request.app.state.settings.database_path).inbox(**target, filter_by=filter_by)
    llm = request.app.state.llm
    cid = (context["thread"] or {}).get("id")
    context.update(preserve_draft=preserve_draft, reply=ReplyService(llm).status(cid), external=llm.provider.name == "openrouter")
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
    if not target or action not in ("send", "read", "retry"):
        raise NotFound
    service = ConversationService(request.app.state.settings.database_path)
    draft = ""
    try:
        if action == "send" and "employee" in target and data.keys() == {"body", "command_id"}:
            llm = request.app.state.llm
            cid = service.send(**target, **data, provider=llm.provider.name)
            ReplyService(llm).run(cid, data["command_id"])
        elif action == "retry" and "employee" in target:
            thread = service.inbox(**target)["thread"]
            ReplyService(request.app.state.llm).retry(thread.get("id"), data, meeting=False)
        elif action == "read" and "employee" in target and data.keys() in (
                {"through"}, {"through", "body"}, {"through", "body", "command_id"}):
            draft = data.get("body", "")
            service.read(**target, through=identifier(data["through"]))
        elif action == "read" and "event" in target and not data:
            service.read_event(**target)
        else:
            raise ValueError
    except ValueError:
        error = {"send": "Проверьте форму. Сообщение должно содержать от 1 до 4000 символов.",
                 "retry": "Обновите диалог и проверьте запрос.",
                 "read": "Проверьте отметку прочтения."}[action]
        return render(request, target, 422, error, data.get("body", ""), preserve_draft=action == "retry")
    except StaleVersion:
        return render(request, target, 409, "Форма уже отправлена. Проверьте историю диалога.",
                      data.get("body", ""), preserve_draft=action == "retry")
    url = "/inbox?" + str(request.query_params)
    if not is_partial(request) and not draft:
        return RedirectResponse(url, status_code=303)
    response = render(request, target, draft=draft, preserve_draft=action == "retry")
    response.headers["HX-Replace-Url"] = url
    return response
