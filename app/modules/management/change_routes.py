from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from app.core.forms import FormData, is_partial
from app.modules.projects.routes import identifier, templates
from app.modules.projects.service import NotFound, StaleVersion

from .changes import COMMANDS, ChangeService, InvalidChange

router = APIRouter(prefix="/projects/{project_id}/changes")
NOTICES = dict(register="Участник добавлен в реестр.", submit="Запрос передан на согласование.",
               contact="Итог общения записан.", decide="Решение зафиксировано.")


def render(request, pid, status=200, error=None, action=None, draft=None, notice=None):
    context = ChangeService(request.app.state.settings.database_path).page(pid)
    context.update(page="changes", partial=is_partial(request), csrf=request.app.state.csrf,
                   error=error, action=action, draft=draft or {}, notice=notice)
    headers = {"Cache-Control": "no-store", "Vary": "HX-Request"}
    if error:
        headers["HX-Push-Url"] = "false"
    elif notice:
        headers["HX-Replace-Url"] = f"/projects/{pid}/changes"
    return templates.TemplateResponse(request=request, name="pages/changes.html", context=context,
                                      status_code=status, headers=headers)


@router.get("")
def changes_page(request: Request, project_id: str):
    return render(request, identifier(project_id))


@router.post("/{action}")
def change_control(request: Request, project_id: str, action: str, data: FormData):
    pid = identifier(project_id)
    if action not in COMMANDS:
        raise NotFound
    if request.query_params:
        return render(request, pid, 422, "Отправьте форму со страницы изменений.")
    try:
        ChangeService(request.app.state.settings.database_path).apply(pid, action, data)
    except StaleVersion:
        return render(request, pid, 409, "Проект или день изменился. Сверьте данные перед повтором.", action, data)
    except InvalidChange as exc:
        return render(request, pid, 422, str(exc), action, data)
    except ValidationError:
        return render(request, pid, 422, "Проверьте обязательные поля и выбранные значения.", action, data)
    if is_partial(request):
        return render(request, pid, notice=NOTICES[action])
    return RedirectResponse(f"/projects/{pid}/changes", status_code=303)
