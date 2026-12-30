import secrets
from html import escape
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import Settings
from app.core.forms import FormError, is_partial
from app.integrations.llm.openrouter import OpenRouterProvider
from app.integrations.llm.service import LLMService
from app.modules.communication.meeting_routes import router as meeting_router
from app.modules.communication.proposal_routes import router as proposal_router
from app.modules.communication.routes import router as inbox_router
from app.modules.management.budget_routes import router as budget_router
from app.modules.management.change_routes import router as change_router
from app.modules.management.routes import router as risk_router
from app.modules.projects.routes import router
from app.modules.projects.service import NotFound


def create_app(settings: Settings | None = None) -> FastAPI:
    application = FastAPI(title="NIRA", docs_url=None, redoc_url=None)
    application.state.settings = settings or Settings.from_env()

    config = application.state.settings
    if config.provider == "openrouter":
        provider = OpenRouterProvider(config.openrouter_api_key, max_retry_after=config.max_retry_after)
        application.state.llm = LLMService(config.database_path, provider)
    else:
        application.state.llm = LLMService(config.database_path)
    application.state.csrf = secrets.token_urlsafe(32)
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    application.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"))
    application.include_router(router)
    application.include_router(risk_router)
    application.include_router(budget_router)
    application.include_router(change_router)
    application.include_router(inbox_router)
    application.include_router(meeting_router)
    application.include_router(proposal_router)

    @application.exception_handler(FormError)
    @application.exception_handler(NotFound)
    async def page_error(request: Request, exc: FormError | NotFound):
        status, message = 404, "Страница не найдена."
        if isinstance(exc, FormError):
            status, message = exc.status_code, exc.detail
        headers = {"Vary": "HX-Request", "Cache-Control": "no-store"}
        body = f'<p role="alert">{escape(message)}</p>'
        if is_partial(request):
            headers.update({"HX-Retarget": "#feedback", "HX-Reswap": "innerHTML",
                            "HX-Push-Url": "false"})
        else:
            body = ('<!doctype html><html lang="ru"><meta charset="utf-8">'
                    '<title>Ошибка · NIRA</title>' + body + '<a href="/projects">Проекты</a></html>')
        return HTMLResponse(body, status_code=status, headers=headers)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
