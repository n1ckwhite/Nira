import asyncio
import json
import re
import sqlite3

import httpx
import pytest

from app.config import Settings
from app.db.connection import connect
from app.db.migrate import migrate
from app.main import create_app

pytestmark = pytest.mark.anyio
PROJECT = {"key": " pm ", "name": "План", "methodology": "Scrum"}
ISSUE = {"title": "Проверить <script>", "type": "Task", "priority": "Medium"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client(settings):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(settings)),
        base_url="http://127.0.0.1:8000",
    )


@pytest.fixture
async def web(tmp_path):
    settings = Settings(tmp_path)
    migrate(settings.database_path)
    async with client(settings) as browser:
        page = await browser.get("/projects")
        assert page.status_code == 200
        token = re.search('name="csrf" value="([^"]+)"', page.text)[1]
        yield browser, {"csrf": token}, settings


async def test_create_restart_and_scope(web):
    browser, token, settings = web
    for key in [" pm ", "WEB"]:
        result = await browser.post("/projects", data={**token, **PROJECT, "key": key})
        assert result.status_code == 303
        url = result.headers["location"]
        assert "Создать задачу" in (await browser.get(url)).text
        for number in [1, 2]:
            result = await browser.post(url + "/issues", data={**token, **ISSUE})
            assert result.status_code == 303
            assert result.headers["location"] == f"{url}/issues/{number}"

    async with client(settings) as restarted:
        assert "План" in (await restarted.get("/projects")).text
        for pid, key in [(1, "PM"), (2, "WEB")]:
            page = await restarted.get(f"/projects/{pid}")
            assert f"{key}-2" in page.text and "Backlog" in page.text
            issue = await restarted.get(f"/projects/{pid}/issues/1")
            assert f"{key}-1" in issue.text and "&lt;script&gt;" in issue.text

    with connect(settings.database_path) as db:
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT COUNT(*) FROM workflow_transitions GROUP BY workflow_id").fetchall() == [(14,)] * 3
        assert db.execute("SELECT COUNT(DISTINCT state_id) FROM issues").fetchone() == (2,)
        events = db.execute("""SELECT payload FROM domain_events e JOIN workspaces w
                               ON e.workspace_id=w.id AND e.virtual_date=w.virtual_date
                               WHERE actor='user' ORDER BY e.id""").fetchall()
        assert [json.loads(payload)["state"] for payload, in events] == [
            "Draft", "backlog", "backlog",
        ] * 2


async def test_reject_invalid_or_conflicting_input(web):
    browser, token, settings = web
    for change in [{"key": "a-1"}, {"name": " "}, {"methodology": "?"}]:
        page = await browser.post("/projects", data={**token, **PROJECT, **change})
        assert page.status_code == 422 and 'role="alert"' in page.text
    data = {**token, **PROJECT}
    assert (await browser.post("/projects", data=data)).status_code == 303
    duplicate = await browser.post("/projects", data={**data, "key": "PM"})
    assert duplicate.status_code == 409 and "уже" in duplicate.text
    for change in [{"title": " "}, {"type": "?"}, {"priority": "?"}]:
        page = await browser.post("/projects/1/issues", data={**token, **ISSUE, **change})
        assert page.status_code == 422 and 'role="alert"' in page.text
    missing = await browser.post("/projects/2/issues", data={**token, **ISSUE})
    assert missing.status_code == 404
    with connect(settings.database_path) as db:
        assert db.execute("SELECT count(*) FROM domain_events").fetchone() == (1,)
        assert not db.execute("SELECT id FROM issues").fetchall()


async def test_protect_writes(web):
    browser, token, settings = web
    assert (await browser.post("/projects", data=PROJECT)).status_code == 403
    for header in ["Host", "Origin"]:
        response = await browser.post("/projects", headers={header: "https://invalid.example"},
                                      data={**token, **PROJECT})
        assert response.status_code in (400, 403)
    with connect(settings.database_path) as db:
        assert not db.execute("SELECT id FROM workspaces").fetchall()


async def test_failed_audit_rolls_back_creation(web):
    browser, token, settings = web
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_event BEFORE INSERT ON domain_events
                      BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await browser.post("/projects", data={**token, **PROJECT})
        assert db.execute("SELECT count(*) FROM workflows").fetchone() == (1,)
        assert not db.execute("SELECT id FROM projects").fetchall()
        assert not db.execute("SELECT id FROM workspaces").fetchall()


async def test_workspace_date_and_issue_rollback(web):
    browser, token, settings = web
    with connect(settings.database_path) as db:
        db.execute("INSERT INTO workspaces(id,name,virtual_date) VALUES (1,'Demo','2032-03-01')")
        await browser.post("/projects", data={**token, **PROJECT})
        db.execute("UPDATE workspaces SET virtual_date='2032-03-02' WHERE id=1")
        db.execute("""CREATE TRIGGER reject_issue AFTER INSERT ON domain_events
                      BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await browser.post("/projects/1/issues", data={**token, **ISSUE})
        assert not db.execute("SELECT id FROM issues").fetchall()
        db.execute("DROP TRIGGER reject_issue")
        response = await browser.post("/projects/1/issues", data={**token, **ISSUE})
        assert response.headers["location"] == "/projects/1/issues/1"
        assert db.execute("SELECT event_type, virtual_date, issue_id FROM domain_events "
                          "ORDER BY id").fetchall() == [
            ("project.created", "2032-03-01", None),
            ("issue.created", "2032-03-02", 1),
        ]


async def test_invalid_identifiers(web):
    browser, token, settings = web
    await browser.post("/projects", data={**token, **PROJECT})
    for path in ["/projects/1/issues/1", "/projects/999999999999999999999999"]:
        assert (await browser.get(path)).status_code == 404


async def test_parallel_creations_get_distinct_numbers(web):
    browser, token, settings = web
    await browser.post("/projects", data={**token, **PROJECT})
    results = await asyncio.gather(*[
        browser.post("/projects/1/issues", data={**token, **ISSUE})
        for _ in range(5)
    ])
    assert {result.headers["location"] for result in results} == {
        f"/projects/1/issues/{n}" for n in range(1, 6)
    }


HX = {"HX-Request": "true", "Origin": "http://127.0.0.1:8000"}


async def test_local_shell_and_negotiated_navigation(web):
    browser, token, settings = web
    full = await browser.get("/projects")
    assert "HX-Request" in full.headers["vary"]
    assert 'src="/static/vendor/htmx/htmx.min.js"' in full.text
    for asset in ["htmx.min.js", "LICENSE"]:
        assert (await browser.get("/static/vendor/htmx/" + asset)).is_success
    assert "Zero-Clause BSD" in (await browser.get("/static/vendor/htmx/LICENSE")).text
    fragment = await browser.get("/projects", headers=HX)
    assert "HX-Request" in fragment.headers["vary"]
    assert "<html" not in fragment.text and "<form" in fragment.text
    assert 'hx-post="/projects"' in fragment.text
    assert 'action="/projects"' in fragment.text
    assert 'href="/projects/1"' not in fragment.text


async def test_htmx_success_and_visible_errors(web):
    browser, token, settings = web
    data = {**token, **PROJECT}
    created = await browser.post("/projects", data=data, headers=HX)
    assert created.status_code == 200 and created.headers["hx-push-url"] == "/projects/1"
    assert "<html" not in created.text and "Создать задачу" in created.text
    duplicate = await browser.post("/projects", data=data, headers=HX)
    assert duplicate.status_code == 409 and "уже занят" in duplicate.text
    assert 'value="План"' in duplicate.text and "hx-push-url" not in duplicate.headers
    url = "/projects/1/issues"
    invalid = await browser.post(url, data={**token, **ISSUE, "type": "!"}, headers=HX)
    assert invalid.status_code == 422 and 'role="alert"' in invalid.text
    assert "&lt;script&gt;" in invalid.text and "<html" not in invalid.text
    result = await browser.post(url, data={**token, **ISSUE}, headers=HX)
    assert result.headers["hx-push-url"] == url + "/1"
    assert "PM-1" in result.text and 'href="/projects/1"' in result.text
    with connect(settings.database_path) as db:
        day = db.execute("SELECT virtual_date FROM workspaces").fetchone()[0]
        assert day in result.text


async def test_htmx_cannot_bypass_form_protection(web):
    browser, token, settings = web
    for headers, extra in [(HX, {"csrf": "wrong"}), ({**HX, "Origin": "null"}, token),
                           ({**HX, "Origin": "http://127.0.0.1:9000"}, token)]:
        result = await browser.post("/projects", data={**PROJECT, **extra}, headers=headers)
        assert result.status_code == 403 and 'role="alert"' in result.text
        assert result.headers["hx-retarget"] == "#feedback"
        assert token["csrf"] not in result.text
    assert (await browser.get("/projects", headers={**HX, "Host": "invalid.example"})).status_code == 400
    with connect(settings.database_path) as db:
        assert not db.execute("SELECT id FROM projects").fetchall()
