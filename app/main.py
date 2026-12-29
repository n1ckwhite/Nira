import secrets
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import Settings
from app.modules.projects.routes import router
from app.modules.projects.service import NotFound


def create_app(settings: Settings | None = None) -> FastAPI:
    application = FastAPI(title="NIRA", docs_url=None, redoc_url=None)
    application.state.settings = settings or Settings.from_env()

    application.state.csrf = secrets.token_urlsafe(32)
    application.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    application.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"))
    application.include_router(router)

    @application.exception_handler(NotFound)
    async def missing(request: Request, exc: NotFound):
        return HTMLResponse('Страница не найдена. <a href="/projects">Проекты</a>', status_code=404)

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
