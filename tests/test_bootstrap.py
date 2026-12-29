import asyncio

import httpx

from app.main import app, create_app


async def get_health(application):
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        return await client.get("/health")


def test_offline_start(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("NIRA_DATA_DIR", str(tmp_path))
    local = create_app()
    assert local is not app
    assert local.state.settings.data_dir == tmp_path
    assert local.state.settings.provider == "fake"
    response = asyncio.run(get_health(local))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert not list(tmp_path.iterdir())


def test_key_is_private(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy-test-key")
    local = create_app()
    assert local.state.settings.provider == "openrouter"
    assert "dummy-test-key" not in repr(local.state.settings)
    assert asyncio.run(get_health(local)).json() == {"status": "ok"}
