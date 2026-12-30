from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from app.core.forms import is_partial, parse_form
from app.modules.company.schemas import rubles
from app.modules.projects.routes import identifier, templates
from app.modules.projects.service import NotFound

from .budget import BudgetService, Conflict, InvalidDay, InvalidValues, money

router = APIRouter(prefix="/projects/{project_id}/budget")
LABELS = dict(work="Работа", services="Услуги", equipment="Оборудование", licenses="Лицензии", other="Прочее")


def service(request):
    return BudgetService(request.app.state.settings.database_path)


def render(request, pid, day=None, status=200, error=None, action=None, draft=None, notice=None):
    budget = service(request)
    try:
        context = budget.report(pid, day)
    except InvalidDay:
        context = budget.report(pid)
        status, error = 422, "Проверьте дату. Доступны текущий и прошлые виртуальные дни."
    context.update(partial=is_partial(request), page="budget", csrf=request.app.state.csrf,
                   labels=LABELS, money=money, rubles=rubles, error=error, action=action,
                   draft=draft or {}, notice=notice, plan_conflict=status == 409)
    headers = {"Cache-Control": "no-store", "Vary": "HX-Request"}
    if error:
        headers["HX-Push-Url"] = "false"
    elif notice:
        headers["HX-Replace-Url"] = f"/projects/{pid}/budget"
    return templates.TemplateResponse(request=request, name="pages/budget.html", context=context,
                                      status_code=status, headers=headers)


@router.get("")
def budget_page(request: Request, project_id: str, day: str | None = None):
    pid = identifier(project_id)
    if any(key != "day" for key in request.query_params) or len(request.query_params.getlist("day")) > 1:
        return render(request, pid, status=422, error="Проверьте параметры отчёта.")
    return render(request, pid, day)


async def budget_form(request: Request, project_id: str, action: str):
    if action != "evm":
        return await parse_form(request, 16)
    count = await run_in_threadpool(service(request).baseline_size, identifier(project_id))
    # value_ + 19-digit ID + "=" + 20 characters (comma encoded as %2C) + "&".
    return await parse_form(request, max(16, count + 3), max_bytes=max(65536, 256 + 49 * count))


@router.post("/{action}")
def change_budget(request: Request, project_id: str, action: str, data: dict = Depends(budget_form)):
    pid = identifier(project_id)
    if action not in ("plan", "expense", "evm"):
        raise NotFound
    expected_day = data.pop("expected_day", None)
    if request.query_params or not expected_day:
        return render(request, pid, status=422, error="Отправьте форму из бюджета проекта.")
    try:
        if action == "evm":
            service(request).value_baseline(pid, data, expected_day=expected_day)
            notice = "Денежные оценки базового плана сохранены."
        elif action == "plan":
            if "confirm_version" in data:
                data["expected_version"] = data.pop("confirm_version")
            service(request).revise(pid, data, expected_day=expected_day)
            notice = "Бюджет сохранён."
        else:
            service(request).record_expense(pid, data, expected_day=expected_day)
            notice = "Расход учтён."
    except (InvalidValues, ValidationError):
        error = ("Укажите суммы для всех задач с точностью до копейки. Итог от 0,01 до 92 233 720 368 547 758,07 ₽."
                 if action == "evm" else
                 "Проверьте обязательные поля и суммы в рублях. Допустимо до двух знаков после запятой.")
        return render(request, pid, status=422, action=action, draft=data, error=error)
    except Conflict as exc:
        return render(request, pid, status=409, action=action, error=str(exc),
                      draft=data)
    if is_partial(request):
        return render(request, pid, notice=notice)
    return RedirectResponse(f"/projects/{pid}/budget", status_code=303)
