from secrets import token_hex

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from app.core.forms import FormData, is_partial, parse_form
from app.modules.company.capacity import CapacityError
from app.modules.projects.routes import identifier, templates
from app.modules.projects.service import StaleVersion

from .meetings import MeetingService
from .replies import ReplyService

router = APIRouter(prefix="/meetings")


def service(request):
    return MeetingService(request.app.state.settings.database_path)


def render(request, mid=None, pid=None, status=200, error=None, draft=None, action=None):
    context = service(request).page(mid, pid)
    llm = request.app.state.llm
    context.update(reply=ReplyService(llm).status(mid), external=llm.provider.name == "openrouter")
    context.update(partial=is_partial(request), page="meetings", csrf=request.app.state.csrf,
                   command_id=token_hex(16), error=error, draft=draft or {}, action=action)
    return templates.TemplateResponse(request=request, name="pages/meetings.html", context=context,
                                      status_code=status, headers={"Cache-Control": "no-store", "Vary": "HX-Request"})


@router.get("")
def index(request: Request):
    return render(request)


@router.get("/new/{project}")
def new(request: Request, project: str):
    return render(request, pid=identifier(project))


@router.get("/{meeting}")
def detail(request: Request, meeting: str):
    return render(request, mid=identifier(meeting))


async def roster_form(request: Request):
    # One checkbox per attendee. Keep the shared body size, duplicate and CSRF checks.
    return await parse_form(request, None)


@router.post("/new/{project}")
def create(request: Request, project: str, data: dict = Depends(roster_form)):
    return submit(request, data, "create", pid=identifier(project))


@router.post("/{meeting}/{action}")
def update(request: Request, meeting: str, action: str, data: FormData):
    return submit(request, data, action, mid=identifier(meeting))


def submit(request, data, action, mid=None, pid=None):
    meetings = service(request)
    try:
        if pid:
            fields = {k: v for k, v in data.items() if not k.startswith("member_")}
            members = [identifier(k[7:]) for k in data if k.startswith("member_") and data[k] == "on"]
            if len(fields) + len(members) != len(data):
                raise ValueError
            mid = meetings.create(pid, members, fields)
        elif action == "send":
            llm = request.app.state.llm
            raw = data.get("recipient", "")
            if raw and not (raw.isascii() and raw.isdecimal() and len(raw) <= 19):
                raise ValueError
            message = {k: v for k, v in data.items() if k != "recipient"}
            cid = meetings.send(mid, message, provider=llm.provider.name, recipient=int(raw) if raw else None)
            ReplyService(llm).run(cid, message["command_id"])
        elif action == "retry":
            ReplyService(request.app.state.llm).retry(mid, data, meeting=True)
        else:
            meetings.update(mid, action, data)
    except StaleVersion:
        return render(request, mid, pid, 409, "Данные изменились. Проверьте встречу и повторите действие.", data, action)
    except ValueError as exc:
        error = str(exc) if isinstance(exc, CapacityError) else "Проверьте поля формы, состав участников и даты."
        return render(request, mid, pid, 422, error, data, action)
    url = f"/meetings/{mid}"
    if not is_partial(request):
        return RedirectResponse(url, status_code=303)
    response = render(request, mid, action=action if action in ("send", "retry") else None)
    response.headers["HX-Replace-Url" if not pid else "HX-Push-Url"] = url
    return response
