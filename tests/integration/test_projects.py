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


@pytest.fixture
async def workflow(web):
    browser, token, settings = web
    await browser.post("/projects", data={**token, **PROJECT})
    created = await browser.post("/projects/1/issues", data={**token, **ISSUE})
    url = created.headers["location"]

    async def submit(target, version, status=200, **extra):
        response = await browser.post(
            url + "/move", headers={"HX-Request": "true"},
            data={**token, "target": target, "expected_version": str(version), **extra},
        )
        assert response.status_code == status
        assert "<html" not in response.text
        return response.text

    return submit, url, settings


async def test_workflow_restart_reopen_and_conflict(workflow):
    submit, url, settings = workflow
    assert "Недопустимый" in await submit("done", 1, 422)
    await submit("todo", "1.0", 422)
    await submit("todo", 1, 422, virtual_date="2099-01-01")
    for version, target in enumerate(["todo", "in_progress", "code_review", "qa", "done"], 1):
        await submit(target, version)
    stale = await submit("in_progress", 5, 409)
    assert 'name="expected_version" value="6"' in stale and ">Done<" in stale
    await submit("cancelled", 6, 422)
    await submit("block", 6, 422, reason="test")
    await submit("in_progress", 6)
    async with client(settings) as restarted:
        page = await restarted.get(url)
        assert ">In Progress<" in page.text and 'value="7"' in page.text
    with connect(settings.database_path) as db:
        events = db.execute("SELECT payload FROM domain_events WHERE issue_id=1 ORDER BY id").fetchall()
        assert len(events) == 7
        assert json.loads(events[-1][0])["from"] == "done"
        assert db.execute("""SELECT old_status, new_status FROM issue_status_history
                             WHERE issue_id=1 AND sequence=7""").fetchone() == ("done", "in_progress")


async def test_blocker_separate_from_state_and_cancel_terminal(workflow):
    submit, _, settings = workflow
    await submit("block", 1, 422, reason="  ")
    page = await submit("block", 1, reason="<wait>")
    assert "&lt;wait&gt;" in page and ">Backlog<" in page
    await submit("todo", 2, 422)
    await submit("block", 2, 422, reason="again")
    await submit("unblock", 2)
    await submit("todo", 3)
    await submit("block", 4, reason="waiting")
    assert ">Cancelled<" in await submit("cancelled", 5)
    await submit("in_progress", 6, 422)
    await submit("block", 6, 422, reason="test")
    with connect(settings.database_path) as db:
        assert db.execute("SELECT count(*) FROM issue_blockers WHERE resolved_date=opened_date").fetchone() == (2,)
        assert db.execute("SELECT version FROM issues").fetchone() == (6,)


async def test_move_audit_failure_rolls_back_blocker_and_version(workflow):
    submit, _, settings = workflow
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_move BEFORE INSERT ON domain_events
                      BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await submit("block", 1, reason="waiting")
        assert db.execute("SELECT version FROM issues").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM issue_blockers").fetchone() == (0,)


async def test_move_uses_project_workflow_and_csrf(web, workflow):
    browser, token, settings = web
    submit, url, _ = workflow
    await browser.post("/projects", data={**token, **PROJECT, "key": "OTHER"})
    await browser.post("/projects/2/issues", data={**token, **ISSUE})
    with connect(settings.database_path) as db, db:
        db.execute("""DELETE FROM workflow_transitions WHERE workflow_id=(
                      SELECT id FROM workflows WHERE project_id=1)""")
    await submit("todo", 1, 422)
    move = "/projects/2/issues/1/move"
    data = {"target": "todo", "expected_version": "1"}
    assert (await browser.post(move, data=data)).status_code == 403
    result = await browser.post(move, data={**token, **data})
    assert result.status_code == 303
    assert ">To Do<" in (await browser.get(result.headers["location"])).text
    assert ">Backlog<" in (await browser.get(url)).text


async def test_issue_history_sequence_date_and_restart(workflow):
    submit, url, settings = workflow
    with connect(settings.database_path) as db:
        db.execute("UPDATE workspaces SET virtual_date='2031-02-03'")
    await submit("block", 1, reason="<wait>")
    await submit("todo", 2, 422)
    await submit("unblock", 2)
    await submit("todo", 3)
    await submit("block", 4, reason="pending")
    await submit("cancelled", 4, 409)
    page = await submit("cancelled", 5)
    assert "История изменений" in page and "&lt;wait&gt;" in page and "<wait>" not in page
    async with client(settings) as restarted:
        history = (await restarted.get(url)).text
        assert "2031-02-03" in history and "&lt;wait&gt;" in history
        assert history.index("№6") < history.index("№2")
    with connect(settings.database_path) as db:
        assert db.execute("""SELECT sequence, old_status, new_status FROM issue_status_history
                             WHERE issue_id=1 ORDER BY sequence""").fetchall() == [
            (1, None, "backlog"), (4, "backlog", "todo"), (6, "todo", "cancelled")]
        assert db.execute("""SELECT h.sequence, h.old_reason, h.new_reason FROM issue_change_history h
                             JOIN domain_events e ON e.id=h.event_id AND e.issue_id=h.issue_id
                             WHERE h.virtual_date=e.virtual_date AND h.virtual_date='2031-02-03'
                             ORDER BY e.id""").fetchall() == [
            (2, None, "<wait>"), (3, "<wait>", None), (4, None, None),
            (5, None, "pending"), (6, "pending", None)]


async def test_status_history_failure_rolls_back_cancellation(workflow):
    submit, _, settings = workflow
    await submit("block", 1, reason="waiting")
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_status BEFORE INSERT ON issue_status_history
                      BEGIN SELECT RAISE(ABORT, 'history failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="history failed"):
            await submit("cancelled", 2)
        assert db.execute("SELECT version FROM issues").fetchone() == (2,)
        assert db.execute("SELECT resolved_date FROM issue_blockers").fetchone() == (None,)
        assert db.execute("SELECT count(*) FROM domain_events WHERE issue_id=1").fetchone() == (2,)
        assert db.execute("SELECT count(*) FROM issue_change_history").fetchone() == (2,)


BACKLOG = "/projects/1/backlog"


@pytest.fixture
async def backlog(web):
    browser, token, settings = web
    await browser.post("/projects", data={**token, **PROJECT})
    for title, kind in [("Запуск", "Epic"), ("Вход в систему", "Story"), ("Сбой", "Bug")]:
        await browser.post("/projects/1/issues", data={**token, **ISSUE, "title": title, "type": kind})
    return browser, {**token, "expected_version": "1", "rank": "1", "priority": "High",
                     "epic_id": "1", "sp": "0", "hours": "1,5"}, settings


async def test_backlog_rank_estimates_filter_restart(backlog):
    browser, data, settings = backlog
    saved = await browser.post(BACKLOG + "/3?type=Bug", data=data, headers=HX)
    assert saved.status_code == 200 and "<html" not in saved.text
    assert "Сбой" in saved.text and "Вход в систему" not in saved.text
    assert saved.headers["HX-Replace-Url"] == BACKLOG + "?type=Bug"
    async with client(settings) as restarted:
        page = await restarted.get(BACKLOG)
        assert page.text.index("PM-3</a>") < page.text.index("PM-1</a>") < page.text.index("PM-2</a>")
        filtered = await restarted.get(BACKLOG + "?epic=1&priority=High&q=сБО")
        assert "PM-3</a>" in filtered.text and "PM-2</a>" not in filtered.text
        assert "1:30" in filtered.text
        assert "Сбросить" in (await restarted.get(BACKLOG + "?type=Spike")).text
        assert (await restarted.post(BACKLOG + "/2", data=data)).status_code == 403
    assert (await browser.post(BACKLOG + "/2", data=data)).status_code == 409
    with connect(settings.database_path) as db:
        assert db.execute("""SELECT number, rank, version, sp, planned_minutes, epic_id
                             FROM issues ORDER BY rank""").fetchall() == [
            (3, 1, 2, 0, 90, 1), (1, 2, 2, None, None, None), (2, 3, 2, None, None, None)]
        assert db.execute("SELECT count(*) FROM issue_change_history").fetchone() == (6,)
        assert db.execute("SELECT count(*) FROM issue_status_history").fetchone() == (3,)
    changed = dict(data, expected_version="2", rank="3", sp="8", hours="1:30")
    assert (await browser.post(BACKLOG + "/3", data=changed)).status_code == 303
    with connect(settings.database_path) as db:
        assert db.execute("SELECT sp, planned_minutes FROM issues WHERE number=3").fetchone() == (8, 90)
        assert db.execute("SELECT number FROM issues ORDER BY rank").fetchall() == [(1,), (2,), (3,)]


async def test_backlog_validation_scope_and_rollback(backlog):
    browser, data, settings = backlog
    await browser.post("/projects", data={**PROJECT, "key": "ALT", "csrf": data["csrf"]})
    await browser.post("/projects/2/issues", data={**ISSUE, "type": "Epic", "csrf": data["csrf"]})
    for invalid in [dict(rank="4"), dict(rank="0"), dict(sp="-1"), dict(hours="1:60"),
                    dict(hours="NaN"), dict(epic_id="2"), dict(epic_id="4"), dict(priority="x")]:
        result = await browser.post(BACKLOG + "/3", data=data | invalid, headers=HX)
        assert result.status_code == 422 and 'role="alert"' in result.text
    assert (await browser.post(BACKLOG + "/1", data=data)).status_code == 422
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_rank BEFORE INSERT ON issue_change_history
                      WHEN NEW.issue_id=3 BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await browser.post(BACKLOG + "/3", data=data)
        assert db.execute("SELECT rank, version FROM issues ORDER BY id").fetchall() == [
            (1, 1), (2, 1), (3, 1), (1, 1)]
        assert db.execute("SELECT count(*) FROM domain_events").fetchone() == (6,)


async def test_backlog_keeps_blocker_and_distinguishes_unset_from_zero(backlog):
    browser, data, settings = backlog
    url = "/projects/1/issues/3"
    move = {"csrf": data["csrf"], "expected_version": "1", "target": "block", "reason": "wait"}
    assert (await browser.post(url + "/move", data=move)).status_code == 303
    edit = dict(data, rank="3", expected_version="2", hours="0", sp="")
    assert (await browser.post(BACKLOG + "/3", data=edit)).status_code == 303
    page = await browser.get(BACKLOG + "?edit=3&epic=1")
    assert 'name="hours" placeholder="1:30" value="0:00"' in page.text
    assert 'name="expected_version" value="3"' in page.text
    assert "Заблокировано" in page.text
    assert (await browser.post(BACKLOG + "/3", data=dict(edit, expected_version="3"))).status_code == 303
    unblocked = await browser.post(url + "/move", headers=HX, data={
        "csrf": data["csrf"], "expected_version": "3", "target": "unblock"})
    assert unblocked.status_code == 200 and "План, мин — → 0" in unblocked.text
    assert unblocked.text.count("Блокировка · wait") == 1
    with connect(settings.database_path) as db:
        assert db.execute("SELECT sp, planned_minutes FROM issues WHERE id=3").fetchone() == (None, 0)
        assert db.execute("""SELECT old_reason, new_reason FROM issue_change_history
                             WHERE issue_id=3 ORDER BY sequence""").fetchall() == [
            (None, None), (None, "wait"), ("wait", "wait"), ("wait", None)]


BOARD = "/projects/1/board"


async def test_board_workflow_filters_and_moves(backlog):
    browser, data, settings = backlog
    with connect(settings.database_path) as db:
        db.execute("""UPDATE workflow_states SET name='Проверка кода'
                      WHERE code='code_review' AND workflow_id=(SELECT id FROM workflows WHERE project_id=1)""")
    page = await browser.get(BOARD)
    assert page.status_code == 200 and page.text.count('class="lane"') == 7
    assert page.text.index("Проверка кода") < page.text.index("QA")
    assert "WIP проекта · 0" in page.text and "Без лимита" in page.text
    form = {"csrf": data["csrf"], "target": "todo", "expected_version": "1"}
    url = BOARD + "/issues/3/move?type=Bug"
    moved = await browser.post(url, data=form, headers=HX)
    assert moved.status_code == 200 and "<html" not in moved.text
    assert moved.headers["HX-Replace-Url"] == BOARD + "?type=Bug"
    assert "Сбой" in moved.text and "Вход в систему" not in moved.text
    assert (await browser.post(url, data=form, headers=HX)).status_code == 409
    blocked = await browser.post(url, data=dict(form, target="block", reason="<wait>", expected_version="2"))
    assert blocked.status_code == 303 and blocked.headers["location"] == BOARD + "?type=Bug"
    async with client(settings) as restarted:
        page = await restarted.get(BOARD + "?blocked=1")
        assert "&lt;wait&gt;" in page.text and "Вход в систему" not in page.text
        assert "Снять блокировку" in page.text and "WIP проекта · 0" in page.text
    assert (await browser.post(url, data=dict(form, expected_version="3", target="in_progress"))).status_code == 422


async def test_board_limit_blocks_all_entry_points_and_counts_hidden_work(backlog):
    browser, data, settings = backlog
    form = {"csrf": data["csrf"], "expected_version": "1"}
    limit = BOARD + "/limits/in_progress"
    assert (await browser.post(limit, data={"limit": "1"})).status_code == 403
    for code, value in [("todo", "1"), ("in_progress", "0"), ("in_progress", "1.5")]:
        result = await browser.post(BOARD + "/limits/" + code, data=dict(form, limit=value))
        assert result.status_code == 422
    assert (await browser.post(limit, data=dict(form, limit="1"), headers=HX)).status_code == 200
    assert (await browser.post(limit, data=dict(form, limit="2"))).status_code == 409
    for n in (2, 3):
        assert (await browser.post(f"{BOARD}/issues/{n}/move", data=dict(form, target="todo"))).status_code == 303
    start = dict(form, target="in_progress", expected_version="2")
    url = BOARD + "/issues/2/move"
    assert (await browser.post(url, data=start)).status_code == 303
    assert (await browser.post(url, data=dict(form, target="block", reason="wait", expected_version="3"))).status_code == 303
    for path in (BOARD + "/issues/3/move?type=Bug", "/projects/1/issues/3/move"):
        rejected = await browser.post(path, data=start, headers=HX)
        assert rejected.status_code == 409 and "Достигнут лимит WIP" in rejected.text
    page = await browser.get(BOARD + "?type=Bug")
    assert "Вход в систему" not in page.text and "WIP проекта · 1" in page.text and "WIP 1 / 1" in page.text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT version FROM issues WHERE number=3").fetchone() == (2,)
        assert db.execute("SELECT count(*) FROM issue_change_history WHERE issue_id=3").fetchone() == (2,)
    assert (await browser.post(limit, data=dict(form, expected_version="2", limit=""))).status_code == 303
    assert (await browser.post("/projects/1/issues/3/move", data=start)).status_code == 303


async def test_last_wip_slot_is_atomic_and_project_scoped(backlog):
    browser, data, settings = backlog
    form = {"csrf": data["csrf"], "expected_version": "1"}
    limit = BOARD + "/limits/in_progress"
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_limit BEFORE INSERT ON domain_events
                      WHEN NEW.event_type='workflow.wip_changed'
                      BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await browser.post(limit, data=dict(form, limit="1"))
        assert db.execute("SELECT count(wip_limit) FROM workflow_states").fetchone() == (0,)
        db.execute("DROP TRIGGER reject_limit")
    assert (await browser.post(limit, data=dict(form, limit="1"))).status_code == 303
    await browser.post("/projects", data={**PROJECT, "key": "ALT", "csrf": data["csrf"]})
    second = await browser.get("/projects/2/board")
    assert "WIP 0 / 1" not in second.text and "Сбой" not in second.text
    paths = [BOARD + "/issues/2/move", "/projects/1/issues/3/move"]
    for path in paths:
        await browser.post(path, data=dict(form, target="todo"))
    start = dict(form, target="in_progress", expected_version="2")
    results = await asyncio.gather(*(browser.post(path, data=start, headers=HX) for path in paths))
    assert sorted(result.status_code for result in results) == [200, 409]
    async with client(settings) as restarted:
        page = await restarted.get(BOARD)
        assert "WIP проекта · 1" in page.text and "WIP 1 / 1" in page.text


async def test_drop_combines_status_rank_and_history(backlog):
    browser, data, settings = backlog
    path = BOARD + "/issues/3/move?type=Bug"
    form = {"csrf": data["csrf"], "target": "todo", "expected_version": "1", "rank": "1"}
    result = await browser.post(path, data=form, headers=HX)
    assert result.status_code == 200 and result.headers["HX-Replace-Url"] == BOARD + "?type=Bug"
    assert 'draggable="true"' in result.text and 'name="rank"' in result.text
    assert (await browser.post(path, data=form, headers=HX)).status_code == 409
    async with client(settings) as restarted:
        page = await restarted.get("/projects/1/issues/3")
        assert "Backlog → To Do" in page.text and "Позиция 3 → 1" in page.text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT number, version FROM issues ORDER BY rank").fetchall() == [
            (3, 2), (1, 2), (2, 2)]
        assert db.execute("SELECT count(*) FROM issue_change_history").fetchone() == (6,)
    # Reordering in the same lane must not create a status transition.
    path = BOARD + "/issues/1/move"
    reorder = dict(form, target="backlog", expected_version="2", rank="3")
    assert (await browser.post(path, data=reorder)).status_code == 303
    with connect(settings.database_path) as db:
        assert db.execute("SELECT number FROM issues ORDER BY rank").fetchall() == [(3,), (2,), (1,)]
        assert db.execute("SELECT count(*) FROM issue_status_history").fetchone() == (4,)


async def test_drop_rejection_and_late_failure_restore_ranks(backlog):
    browser, data, settings = backlog
    path = BOARD + "/issues/3/move"
    form = {"csrf": data["csrf"], "target": "todo", "expected_version": "1", "rank": "1"}
    for invalid in [dict(target="done"), dict(rank="4"), dict(rank="0"), dict(rank="1.0")]:
        result = await browser.post(path, data=form | invalid, headers=HX)
        assert result.status_code == 422 and 'role="alert"' in result.text
        assert result.text.index("PM-1</a>") < result.text.index("PM-3</a>")
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_drop BEFORE INSERT ON issue_status_history
                      BEGIN SELECT RAISE(ABORT, 'drop failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="drop failed"):
            await browser.post(path, data=form)
        assert db.execute("SELECT rank, version FROM issues ORDER BY id").fetchall() == [
            (1, 1), (2, 1), (3, 1)]
        assert db.execute("SELECT count(*) FROM domain_events").fetchone() == (4,)


async def test_drop_same_position_and_blocker_preservation(backlog):
    browser, data, settings = backlog
    path = BOARD + "/issues/3/move"
    form = {"csrf": data["csrf"], "target": "backlog", "expected_version": "1", "rank": "3"}
    assert (await browser.post(path, data=form, headers=HX)).status_code == 200
    block = dict(form, target="block", reason="wait")
    assert (await browser.post(path, data=block)).status_code == 303
    reorder = dict(form, rank="1", expected_version="2")
    assert (await browser.post(path, data=dict(reorder, target="todo"))).status_code == 422
    assert (await browser.post(path, data=reorder)).status_code == 303
    with connect(settings.database_path) as db:
        assert db.execute("SELECT rank, version FROM issues WHERE id=3").fetchone() == (1, 3)
        assert db.execute("SELECT reason, resolved_date FROM issue_blockers").fetchall() == [("wait", None)]
        assert db.execute("SELECT count(*) FROM issue_status_history").fetchone() == (3,)


async def test_issue_details_and_links(web):
    browser, token, settings = web
    for pid, key in enumerate(["PM", "OTHER"], 1):
        await browser.post("/projects", data={**token, **PROJECT, "key": key})
        for _ in range(3):
            await browser.post(f"/projects/{pid}/issues", data={**token, **ISSUE})
    url = "/projects/1/issues/"
    data = {**token, "expected_version": 1, "title": "Изменено", "description": "Текст",
            "priority": "High", "acceptance_criteria": "<script>AC</script>",
            "labels": "api, UI, api", "start_date": "2026-03-01", "due_date": "2026-03-02",
            "parent_id": "2", "predecessors": "3"}
    hx = {"HX-Request": "true"}
    edit = url + "1/details?drawer=board&priority=High"
    result = await browser.post(edit, data=data, headers=hx)
    assert result.status_code == 200 and "<dialog" in result.text
    assert "api, UI" in result.text and "&lt;script&gt;AC" in result.text
    assert "hx-push-url" not in result.headers
    assert (await browser.post(edit, data=data, headers=hx)).status_code == 409
    for patch in ({"parent_id": "1"}, {"parent_id": "4"}, {"predecessors": "1"},
                  {"predecessors": "4"}, {"start_date": "2026-02-29"},
                  {"due_date": "2026-02-28"}, {"title": " "}):
        response = await browser.post(edit, headers=hx, data={**data, "expected_version": 2, **patch})
        assert response.status_code == 422 and 'role="alert"' in response.text
    for number, parent, predecessors in [(2, "1", ""), (3, "", "1"), (2, "", "1")]:
        result = await browser.post(url + f"{number}/details", data={
            **data, "parent_id": parent, "predecessors": predecessors})
        assert result.status_code == 422
    with connect(settings.database_path) as db:
        assert db.execute("SELECT version FROM issues ORDER BY id").fetchall() == [(2,)] + [(1,)] * 5
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    async with client(settings) as restarted:
        page = await restarted.get(url + "1")
        assert "2026-03-02" in page.text and "Изменено" in page.text
        assert 'name="predecessors" value="3"' in page.text
        assert "<script>AC" not in page.text
    clear = {**data, "expected_version": 2, "parent_id": "", "predecessors": "", "labels": ""}
    assert (await browser.post(url + "1/details", data=clear)).status_code == 303
    assert (await browser.post(url + "2/details", data={
        **data, "parent_id": "1", "predecessors": ""})).status_code == 303


async def test_detail_upgrade_and_failed_audit(tmp_path):
    from app.db.migrate import MIGRATIONS

    previous = tmp_path / "previous"
    previous.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:5]:
        (previous / script.name).write_bytes(script.read_bytes())
    settings = Settings(tmp_path)
    path = settings.database_path
    migrate(path, previous)
    async with client(settings) as browser:
        page = await browser.get("/projects")
        token = {"csrf": re.search('name="csrf" value="([^"]+)"', page.text)[1]}
        await browser.post("/projects", data={**token, **PROJECT})
        for _ in range(2):
            await browser.post("/projects/1/issues", data={**token, **ISSUE})
        migrate(path)
        migrate(path)
        with connect(path) as db:
            assert db.execute("SELECT title, labels, parent_id FROM issues").fetchall() == [
                (ISSUE["title"], "", None)] * 2
            db.execute("""CREATE TRIGGER reject_edit BEFORE INSERT ON domain_events
                          BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await browser.post("/projects/1/issues/1/details", data={
                **token, "expected_version": 1, "title": "Failed", "description": "",
                "priority": "Low", "acceptance_criteria": "", "labels": "", "parent_id": "",
                "predecessors": "2", "start_date": "", "due_date": ""})
        with connect(path) as db:
            assert db.execute("SELECT * FROM issue_dependencies").fetchall() == []
            assert db.execute("SELECT title, version FROM issues WHERE id=1").fetchone() == (ISSUE["title"], 1)


async def test_comments_history_and_retries(web, workflow):
    browser, token, settings = web
    submit, url, _ = workflow
    await submit("block", 1, reason="Ждём ответ")
    page = await browser.get(url)
    command = re.search('name="command_id" value="([^"]+)"', page.text)[1]
    first = {**token, "command_id": command, "message": "</textarea><script>1</script>\nГотово"}
    endpoint = url + "/comments"
    with connect(settings.database_path) as db:
        before = db.execute("SELECT * FROM issues").fetchall()
        blocker = db.execute("SELECT * FROM issue_blockers").fetchall()
    result = await browser.post(endpoint, data=first)
    assert result.status_code == 303 and result.headers["location"] == url + "#comments"
    retry = await browser.post(endpoint, data=first, headers=HX)
    assert retry.status_code == 200 and "<main" not in retry.text
    assert retry.text.count("&lt;script&gt;1") == 1 and "<script>" not in retry.text
    assert (await browser.post(endpoint, data={**first, "message": "Другое"}, headers=HX)).status_code == 409
    second = re.search('name="command_id" value="([^"]+)"', retry.text)[1]
    with connect(settings.database_path) as db:
        db.execute("UPDATE workspaces SET virtual_date='2099-01-02'")
        db.commit()
    response = await browser.post(endpoint, headers=HX, data={
        **token, "command_id": second, "message": "Второй"})
    assert response.status_code == 200 and "2099-01-02" in response.text
    assert "Руководитель проекта" in response.text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT * FROM issues").fetchall() == before
        assert db.execute("SELECT * FROM issue_blockers").fetchall() == blocker
        assert db.execute("SELECT count(*) FROM issue_change_history").fetchone() == (2,)
        assert db.execute("SELECT actor FROM domain_events WHERE event_type='issue.commented'").fetchall() == [
            ("user",), ("user",)]
    await browser.post("/projects/1/issues", data={**token, **ISSUE})
    async with client(settings) as restarted:
        history = (await restarted.get(url)).text
        assert history.index("Готово") < history.index("Второй")
        assert "Второй" not in (await restarted.get("/projects/1/issues/2")).text


async def test_comment_rejection_and_rollback(web, workflow):
    browser, token, settings = web
    _, url, _ = workflow
    data = {**token, "message": "Проверка", "command_id": "a" * 32}
    for patch in ({"message": "  "}, {"message": "x" * 4001}, {"actor": "system"},
                  {"virtual_date": "2021-01-01"}, {"command_id": "invalid"}):
        response = await browser.post(url + "/comments", headers=HX, data={**data, **patch})
        assert response.status_code == 422 and 'role="alert"' in response.text
    assert (await browser.post("/projects/2/issues/1/comments", data=data)).status_code == 404
    assert (await browser.post(url + "/comments", data={**data, "csrf": ""})).status_code == 403
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_comment BEFORE INSERT ON issue_comments
                      BEGIN SELECT RAISE(ABORT, 'comment failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="comment failed"):
            await browser.post(url + "/comments", data=data)
        assert not db.execute("SELECT * FROM domain_events WHERE event_type='issue.commented'").fetchall()


async def test_combined_filters_and_assignment(backlog):
    browser, data, settings = backlog
    details = {"csrf": data["csrf"], "expected_version": 1, "title": "Сбой", "priority": "High",
               "description": "", "labels": "", "start_date": "", "due_date": "",
               "acceptance_criteria": "", "parent_id": "", "predecessors": "", "assignee": "user"}
    url = "/projects/1/issues/3/details"
    assert (await browser.post(url, data={**details, "assignee": "system"})).status_code == 422
    assert (await browser.post(url, data=details)).status_code == 303
    filters = "?priority=High&status=backlog&assignee=user"
    for path in (BOARD, BACKLOG):
        result = await browser.get(path + filters + "&q=СБОЙ", headers=HX)
        assert 'data-issue="3"' in result.text and 'data-issue="2"' not in result.text
        assert 'value="backlog" selected' in result.text and 'value="user" selected' in result.text
        free = await browser.get(path + "?assignee=unassigned")
        assert 'data-issue="2"' in free.text and 'data-issue="3"' not in free.text
    move = {"csrf": data["csrf"], "target": "todo", "expected_version": 2}
    response = await browser.post(BOARD + "/issues/3/move" + filters, headers=HX, data=move)
    assert response.headers["HX-Replace-Url"] == BOARD + filters
    assert BACKLOG + filters.replace("&", "&amp;") in response.text
    assert 'data-issue="3"' not in response.text
    async with client(settings) as restarted:
        result = await restarted.get(BACKLOG + "?status=todo&assignee=user")
        assert 'data-issue="3"' in result.text and 'data-issue="1"' not in result.text
    details.update(expected_version=3, assignee="")
    saved = await browser.post(url + "?drawer=board&assignee=user", headers=HX, data=details)
    assert saved.status_code == 200 and 'data-issue="3"' not in saved.text
    assert 'value="user" selected' in saved.text and "Исполнитель" in saved.text


async def test_project_filter_canonical_scope(backlog):
    browser, data, _ = backlog
    token = {"csrf": data["csrf"]}
    await browser.post("/projects", data={**PROJECT, **token, "key": "WEB"})
    for path in (BOARD, BACKLOG):
        switched = await browser.get(path + "?project=2&epic=1&status=backlog&priority=Medium",
                                     headers=HX, follow_redirects=True)
        target = path.replace("/1/", "/2/") + "?priority=Medium&status=backlog"
        assert switched.headers["HX-Push-Url"] == target
        assert 'name="project"' in switched.text and 'value="2" selected' in switched.text
        assert "Сбой" not in switched.text and "Запуск" not in switched.text
        assert (await browser.get(path + "?project=bad")).status_code == 404
    await browser.post("/projects/2/issues", data={**token, **ISSUE})
    page = await browser.get(BOARD + "?project=2&q=web-1", follow_redirects=True)
    assert "WEB-1</a>" in page.text and "PM-1</a>" not in page.text


SPRINTS = "/projects/1/sprints"


async def test_sprint_credit_and_rework(workflow, web):
    submit, url, settings = workflow
    browser, token, _ = web
    with connect(settings.database_path) as db:
        day = db.execute("SELECT virtual_date FROM workspaces").fetchone()[0]
    plan = dict(token, goal="Выпуск <1>", start_date=day, end_date="2099-01-01")

    async def action(path, version, status=200, **extra):
        response = await browser.post(SPRINTS + path, headers=HX,
                                      data=dict(token, expected_version=str(version), **extra))
        assert response.status_code == status
        return response.text

    assert (await browser.post(SPRINTS, data=plan)).status_code == 303
    assert (await browser.post(SPRINTS, data=plan)).status_code == 303
    edit = dict(token, expected_version="1", rank="1", priority="High", sp="3", epic_id="", hours="")
    assert (await browser.post(BACKLOG + "/1", data=edit)).status_code == 303
    await action("/1/add", 1, number="1", issue_version="2")
    await action("/1/start", 1, 409)
    await action("/1/start", 2)
    await action("/2/start", 1, 422)
    for version, target in enumerate(["todo", "in_progress", "code_review", "qa", "done"], 3):
        await submit(target, version)
    await action("/1/close", 8)
    await submit("in_progress", 9)
    await action("/2/start", 1)
    await action("/2/add", 2, number="1", issue_version="10")
    for version, target in enumerate(["code_review", "qa", "done"], 11):
        await submit(target, version)
    await action("/2/close", 6)
    async with client(settings) as restarted:
        page = await restarted.get(SPRINTS)
        assert "Выпуск &lt;1&gt;" in page.text and "Зачтено 3 SP" in page.text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT credit FROM sprint_snapshots ORDER BY sprint_id").fetchall() == [(3,), (None,)]
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE sprint_snapshots SET credit=0 WHERE sprint_id=1")


async def test_sprint_scope_baseline_rollback_and_carryover(backlog):
    browser, edit, settings = backlog
    token = {"csrf": edit["csrf"]}
    with connect(settings.database_path) as db:
        day = db.execute("SELECT virtual_date FROM workspaces").fetchone()[0]
    plan = dict(token, start_date=day, end_date="2099-01-01", goal="Релиз")
    for invalid in [dict(goal=" "), dict(end_date=day), dict(start_date="2026-02-30")]:
        assert (await browser.post(SPRINTS, data=plan | invalid)).status_code == 422
    assert (await browser.post(SPRINTS, data=plan)).status_code == 303
    await browser.post("/projects", data={**PROJECT, **token, "key": "ALT", "methodology": "Kanban"})
    assert (await browser.post("/projects/2/sprints", data=plan)).status_code == 404
    await browser.post("/projects", data={**PROJECT, **token, "key": "ALT2", "methodology": "Scrumban"})
    assert (await browser.post("/projects/3/sprints/1/start", data=dict(token, expected_version="1"))).status_code == 404

    async def action(name, version, status=303, **extra):
        result = await browser.post(SPRINTS + "/1/" + name, data=dict(token, expected_version=str(version), **extra))
        assert result.status_code == status

    await action("close", 1, 422)
    await action("add", 1, 422, number="1", issue_version="1")
    for number, sp in [("2", "3"), ("3", "5")]:
        assert (await browser.post(BACKLOG + "/" + number, data=dict(edit, rank=number, sp=sp))).status_code == 303
        await action("add", int(number) - 1, number=number, issue_version="2")
    await action("start", 3)
    await action("remove", 4, number="3", issue_version="3")
    await action("add", 5, number="3", issue_version="4")
    update = dict(edit, rank="3", sp="7", expected_version="5")
    assert (await browser.post(BACKLOG + "/3", data=update)).status_code == 303
    page = await browser.get(SPRINTS)
    assert "На старте 8 SP" in page.text and "Объём 10 SP" in page.text
    await action("close", 6, 409)
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_close BEFORE INSERT ON domain_events
                      WHEN NEW.event_type='sprint.closed' BEGIN SELECT RAISE(ABORT,'rollback'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="rollback"):
            await action("close", 7)
        assert db.execute("SELECT count(*) FROM sprint_snapshots").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM issues WHERE sprint_id=1").fetchone() == (2,)
        db.execute("DROP TRIGGER reject_close")
    await action("close", 7)
    await action("start", 8, 422)
    with connect(settings.database_path) as db:
        assert db.execute("SELECT count(*) FROM issues WHERE sprint_id IS NOT NULL").fetchone() == (0,)
        assert db.execute("SELECT action,old_sp,new_sp FROM sprint_scope_history ORDER BY event_id").fetchall() == [
            ("add", None, 3), ("add", None, 5), ("remove", 5, None), ("add", None, 5), ("reestimate", 5, 7)]
        assert db.execute("SELECT status,sp,credit FROM sprint_snapshots ORDER BY issue_id").fetchall() == [
            ("backlog", 3, None), ("backlog", 7, None)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


async def test_sprint_only_credits_leaf_and_freezes_estimate(backlog):
    browser, edit, settings = backlog
    token = {"csrf": edit["csrf"]}
    with connect(settings.database_path) as db:
        day = db.execute("SELECT virtual_date FROM workspaces").fetchone()[0]

    async def post(path, version, **fields):
        data = dict(token, expected_version=str(version), **fields)
        assert (await browser.post(path, data=data)).status_code == 303

    path = "/projects/1/issues/"
    await post(path + "3/details", 1, title="Дефект", priority="High", description="", labels="",
               acceptance_criteria="", start_date="", due_date="", predecessors="", parent_id="2")
    plan = dict(token, start_date=day, end_date="2099-01-01", goal="Проверка")
    assert (await browser.post(SPRINTS, data=plan)).status_code == 303
    for n, sp in [(2, "5"), (3, "3")]:
        await post(BACKLOG + "/" + str(n), n - 1, rank=str(n), sp=sp, epic_id="", priority="High", hours="")
        await post(SPRINTS + "/1/add", n - 1, number=str(n), issue_version=str(n))
    assert "Спринт №1" in (await browser.get(BACKLOG)).text
    await post(SPRINTS + "/1/start", 3)
    for n in (2, 3):
        for v, target in enumerate(["todo", "in_progress", "code_review", "qa", "done"], n + 1):
            await post(path + str(n) + "/move", v, target=target)
    await post(SPRINTS + "/1/close", 14)
    await post(BACKLOG + "/3", 10, rank="3", sp="9", epic_id="", priority="High", hours="")
    with connect(settings.database_path) as db:
        assert db.execute("SELECT sp,credit FROM sprint_snapshots ORDER BY issue_id").fetchall() == [
            (5, None), (3, 3)]
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM sprint_scope_history")


async def test_scrum_rules_and_increment(web, workflow):
    browser, token, settings = web
    submit, url, _ = workflow
    with connect(settings.database_path) as db:
        day = db.execute("SELECT virtual_date FROM workspaces").fetchone()[0]
    rules = dict(token, product_goal="Оплата <онлайн>", dor="Есть критерии", dod="Тесты прошли", expected_version="1")
    assert (await browser.post(SPRINTS + "/rules", data=rules)).status_code == 303
    assert (await browser.post(SPRINTS + "/rules", data=rules)).status_code == 409
    assert (await browser.post(SPRINTS + "/rules", data=dict(rules, dod=" "))).status_code == 422
    plan = dict(token, start_date=day, end_date="2099-01-01", goal="Оплата")
    assert (await browser.post(SPRINTS, data=plan)).status_code == 303
    member = dict(token, number="1", issue_version="1", expected_version="1")
    assert (await browser.post(SPRINTS + "/1/add", data=member)).status_code == 422
    assert (await browser.post(SPRINTS + "/1/add", data=dict(member, ready="2"))).status_code == 303
    assert (await browser.post(SPRINTS + "/1/start", data=dict(token, expected_version="2"))).status_code == 303
    for v, target in enumerate(["todo", "in_progress", "code_review", "qa"], 2):
        await submit(target, v)
    assert "DoD" in await submit("done", 6, 422)
    move = dict(token, expected_version="6", target="done", rank="1")
    assert (await browser.post("/projects/1/board/issues/1/move", data=move)).status_code == 422
    await submit("done", 6, 409, accepted="1")
    await submit("done", 6, accepted="2")
    assert (await browser.post(SPRINTS + "/1/close", data=dict(token, expected_version="8"))).status_code == 303
    await submit("in_progress", 8)
    assert (await browser.post(SPRINTS + "/rules", data=dict(rules, expected_version="2", dod="Новые правила"))).status_code == 303
    async with client(settings) as restarted:
        page = (await restarted.get(SPRINTS)).text
        assert "Оплата &lt;онлайн&gt;" in page and "Increment" in page
        assert "Тесты прошли" in page and "Проверить &lt;script&gt;" in page
    with connect(settings.database_path) as db:
        assert db.execute("SELECT credit,acceptance_event FROM sprint_snapshots").fetchone()[0] is None
        assert db.execute("SELECT goal FROM projects").fetchone() == ("",)


async def test_poker_hidden_votes_and_consensus(backlog):
    browser, edit, settings = backlog
    assert (await browser.post(BACKLOG + "/2", data=dict(edit, rank="2", sp="3"))).status_code == 303
    url = "/projects/1/issues/2/poker"
    data = dict(csrf=edit["csrf"], expected_version="2", revision="0")
    assert (await browser.post(url + "/vote", data=dict(data, seats="2", card="4"))).status_code == 422
    vote = dict(data, seats="2", card="13")
    page = await browser.post(url + "/vote", data=vote, headers=HX)
    assert page.status_code == 200 and "Карты открыты" not in page.text
    assert (await browser.post(url + "/vote", data=vote)).status_code == 409
    data["revision"] = re.search('name="revision" value="([0-9]+)"', page.text)[1]
    assert (await browser.post(url + "/agree", data=dict(data, card="5"))).status_code == 422
    async with client(settings) as restarted:
        page = await restarted.get(url)
        assert "Карты открыты" not in page.text and "1 из 2" in page.text
        data["csrf"] = re.search('name="csrf" value="([^"]+)"', page.text)[1]
        page = await restarted.post(url + "/vote", data=dict(data, card="5"), headers=HX)
        assert "Карты открыты" in page.text and "13, 5" in page.text
        data["revision"] = re.search('name="revision" value="([0-9]+)"', page.text)[1]
        assert (await restarted.post(url + "/agree", data=dict(data, card="8"))).status_code == 303
        assert (await restarted.post(url + "/agree", data=dict(data, card="8"))).status_code == 409
    with connect(settings.database_path) as db:
        assert db.execute("SELECT sp,planned_minutes FROM issues WHERE number=2").fetchone() == (8, 90)


async def test_poker_repeat_round_and_atomic_scope_change(web, workflow):
    browser, token, settings = web
    _, url, _ = workflow
    with connect(settings.database_path) as db:
        day = db.execute("SELECT virtual_date FROM workspaces").fetchone()[0]
    plan = dict(token, start_date=day, end_date="2099-01-01", goal="Оценка")
    assert (await browser.post(SPRINTS, data=plan)).status_code == 303
    member = dict(token, number="1", issue_version="1", expected_version="1")
    assert (await browser.post(SPRINTS + "/1/add", data=member)).status_code == 303
    assert (await browser.post(SPRINTS + "/1/start", data=dict(token, expected_version="2"))).status_code == 303
    data = dict(token, expected_version="2", revision="0")
    for card in ("3", "5"):
        for fields in ({"seats": "2"}, {}):
            page = await browser.post(url + "/poker/vote", data=dict(data, card=card, **fields), headers=HX)
            assert page.status_code == 200
            data["revision"] = re.search('name="revision" value="([0-9]+)"', page.text)[1]
        assert f"{card}, {card}" in page.text

    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER reject_estimate BEFORE INSERT ON sprint_scope_history
                      BEGIN SELECT RAISE(ABORT,'scope failure'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="scope failure"):
            await browser.post(url + "/poker/agree", data=dict(data, card="5"))
        assert db.execute("SELECT version,sp FROM issues").fetchone() == (2, None)
        assert db.execute("SELECT count(agreement) FROM poker_rounds").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM domain_events WHERE event_type='poker.agreed'").fetchone() == (0,)
        db.execute("DROP TRIGGER reject_estimate")
    assert (await browser.post(url + "/poker/agree", data=dict(data, card="5"))).status_code == 303
    with connect(settings.database_path) as db:
        assert db.execute("SELECT old_sp,new_sp FROM sprint_scope_history WHERE action='reestimate'").fetchall() == [(None, 5)]
        assert db.execute("SELECT planned_minutes FROM issues").fetchone() == (None,)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


async def test_scrum_scope_and_stale_round(web, workflow):
    browser, token, _ = web
    submit, url, _ = workflow
    await browser.post("/projects", data={**PROJECT, **token, "key": "ALT", "methodology": "Kanban"})
    await browser.post("/projects/2/issues", data={**ISSUE, **token})
    rules = dict(token, product_goal="Цель", dod="Проверено", expected_version="1")
    assert (await browser.post("/projects/2/sprints/rules", data=rules)).status_code == 404
    assert (await browser.get("/projects/2/issues/1/poker")).status_code == 404
    vote = dict(token, revision="0", expected_version="1", card="8", seats="3")
    assert (await browser.post("/projects/2/issues/1/poker/vote", data=vote)).status_code == 404
    assert (await browser.post(url + "/poker/vote", data=vote)).status_code == 303
    await submit("todo", 1)
    page = await browser.get(url + "/poker")
    assert "Начните новый раунд" in page.text
    revision = re.search('name="revision" value="([0-9]+)"', page.text)[1]
    stale = dict(token, revision=revision, expected_version="1", card="5")
    assert (await browser.post(url + "/poker/vote", data=stale)).status_code == 409
    assert (await browser.post(url + "/poker/vote", data=dict(stale, expected_version="2"))).status_code == 422


@pytest.mark.parametrize("method", ["Kanban", "Scrumban"])
async def test_flow_queue_classes_and_capacity_without_sprint(web, method):
    browser, token, settings = web
    await browser.post("/projects", data={**token, **PROJECT, "methodology": method})
    base = "/projects/1/issues"
    for n in (1, 2, 3):
        await browser.post(base, data={**token, **ISSUE})
        assert (await browser.post(f"{base}/{n}/move", data={
            **token, "expected_version": 1, "target": "todo"})).status_code == 303
    edit = {**token, "title": ISSUE["title"], "priority": "Medium", "expected_version": 2,
            "description": "", "labels": "",
            "acceptance_criteria": "", "start_date": "", "due_date": "", "parent_id": "", "predecessors": ""}
    url = base + "/3/details"
    assert (await browser.post(url, data=dict(edit, service_class="unknown"))).status_code == 422
    assert (await browser.post(url, data=dict(edit, service_class="Expedite"))).status_code == 303
    assert (await browser.post(url, data=dict(edit, service_class="Standard"))).status_code == 409
    async with client(settings) as restarted:
        assert "Standard → Expedite" in (await restarted.get(base + "/3")).text
        assert "Взять PM-3" in (await restarted.get(BOARD)).text
    start = {**token, "expected_version": 2, "target": "in_progress"}
    for path in (base + "/1/move", BOARD + "/issues/1/move?type=Bug"):
        result = await browser.post(path, data=start, headers=HX)
        assert result.status_code == 409 and "PM-3" in result.text
    await browser.post(BOARD + "/limits/in_progress", data={**token, "expected_version": 1, "limit": 1})
    assert (await browser.post(BOARD + "/issues/3/move", data=dict(start, expected_version=3))).status_code == 303
    await browser.post(base + "/1/move", data=dict(start, target="block", reason="wait"))
    full = await browser.post(base + "/2/move", data=start)
    assert full.status_code == 409 and "Достигнут лимит WIP" in full.text
    assert "Нет места в In Progress" in (await browser.get(BOARD)).text
    for version, target in enumerate(("code_review", "qa", "done"), 4):
        assert (await browser.post(base + "/3/move", data=dict(
            start, target=target, expected_version=version))).status_code == 303
    assert "Взять PM-2" in (await browser.get(BOARD)).text
    assert (await browser.post(base + "/2/move", data=start)).status_code == 303


@pytest.mark.parametrize("method", ["Waterfall", "Hybrid"])
async def test_phase_plan_and_change_control(web, method):
    browser, token, settings = web
    for key in ("A", "B"):
        await browser.post("/projects", data={**PROJECT, **token, "key": key, "methodology": method})
    url = "/projects/1/phases"
    assert url in (await browser.get("/projects/1")).text
    assert (await browser.post(url + "/baseline", data={"expected_version": 1})).status_code == 403

    async def submit(action, version, status=200, **fields):
        response = await browser.post(url + "/" + action, headers=HX, data={
            **token, "expected_version": version, **fields})
        assert response.status_code == status and "<html" not in response.text
        return response.text

    phase = dict(name="Анализ", milestone="ТЗ", criteria="Подпись заказчика", due="2099-01-10")
    gate = dict(position=1, evidence="Акт <1>")
    await submit("baseline", 1, 422)
    await submit("add", 1, 422, **dict(phase, due="2099-02-30"))
    await submit("add", 1, **phase)
    await submit("gate", 2, 422, **gate)
    await submit("add", 2, 422, **dict(phase, due="2099-01-09"))
    await submit("add", 2, **dict(phase, name="Выпуск", due="2099-01-20"))
    await submit("baseline", 2, 409)
    await submit("baseline", 3)
    await submit("add", 4, 422, **phase)
    await submit("baseline", 4, 422)
    await submit("remove", 4, 422, position=2)
    await submit("gate", 4, 422, position=1, evidence="  ")
    await submit("gate", 4, 422, position=2, evidence="Акт")
    change = dict(position=1, reason="Новые условия", due="2099-01-12")
    await submit("request", 4, 422, **dict(change, due="2099-01-21"))
    await submit("request", 4, **change)
    await submit("gate", 5, 422, **gate)
    await submit("request", 5, 422, **change)
    rejected = await submit("reject", 5, position=1)
    assert "План 2099-01-10" in rejected
    await submit("request", 6, **change)
    await submit("approve", 7, position=1)
    await submit("gate", 8, **gate)
    await submit("request", 9, 422, **change)
    await submit("gate", 9, position=2, evidence="Проверено")
    async with client(settings) as restarted:
        page = (await restarted.get(url)).text
        assert "Все фазы приняты" in page and "Акт &lt;1&gt;" in page
        assert "Базовый срок 2099-01-10" in page and "План 2099-01-12" in page
        assert "Отклонена" in page and "Одобрена" in page
        assert "Анализ" not in (await restarted.get("/projects/2/phases")).text


async def test_phase_scope_and_atomicity(web):
    browser, token, settings = web
    await browser.post("/projects", data={**token, **PROJECT})
    await browser.post("/projects", data={**token, **PROJECT, "key": "ALT", "methodology": "Hybrid"})
    data = dict(token, expected_version=1, name="Фаза", milestone="Итог", criteria="Акт", due="2099-01-01")
    assert (await browser.post("/projects/1/phases/add", data=data)).status_code == 404
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER fail_phase BEFORE INSERT ON domain_events
                      BEGIN SELECT RAISE(ABORT, 'audit'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        await browser.post("/projects/2/phases/add", data=data)
    with connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM project_phases").fetchone() == (0,)


async def test_phase_draft_and_neighbor_deadlines(web):
    browser, token, _ = web
    await browser.post("/projects", data={**PROJECT, **token, "methodology": "Waterfall"})
    url = "/projects/1/phases/"

    async def send(action, version, **fields):
        result = await browser.post(url + action, data={**token, "expected_version": version, **fields})
        return result.status_code

    phase = dict(name="Анализ", milestone="ТЗ", criteria="Подпись", due="2099-01-10")
    assert await send("add", 1, **phase) == 303
    assert await send("remove", 2, position=1) == 303
    assert await send("baseline", 3) == 422
    assert await send("add", 3, **phase) == 303
    assert await send("add", 4, **dict(phase, name="Выпуск", due="2099-01-20")) == 303
    assert await send("baseline", 5) == 303
    assert await send("request", 6, position=1, due="2099-01-18", reason="Согласование") == 303
    assert await send("request", 7, position=2, due="2099-01-15", reason="Ранний выпуск") == 303
    assert await send("approve", 8, position=2) == 303
    assert await send("approve", 9, position=1) == 422
    assert await send("reject", 9, position=1) == 303


async def test_requirement_revisions_and_traceability(web):
    browser, token, settings = web
    url = "/projects/1/requirements"
    for pid, key in enumerate(("PM", "WEB"), 1):
        await browser.post("/projects", data={**token, **PROJECT, "key": key})
        await browser.post(f"/projects/{pid}/issues", data={**token, **ISSUE})
    draft = {**token, "expected_version": "1", "kind": "ФТ", "statement": "Как PM <хочу> отчёт",
             "criteria": "Выгрузка CSV", "links": "PM-1"}
    hx = {"HX-Request": "true"}
    for invalid in ({"criteria": " "}, {"links": "WEB-1"}, {"links": "PM-2"}, {"kind": "?"}):
        response = await browser.post(url + "/add", data=draft | invalid, headers=hx)
        assert response.status_code == 422 and 'role="alert"' in response.text
    assert (await browser.post(url + "/add", data=draft)).status_code == 303
    target = {**token, "expected_version": "2", "number": "1"}
    assert (await browser.post(url + "/approve", data=target | {"number": "1.0"})).status_code == 422
    assert (await browser.post(url + "/approve", data={"number": "1"})).status_code == 403
    approved = await browser.post(url + "/approve", data=target, headers=hx)
    assert approved.status_code == 200 and "Утверждено" in approved.text and "<body" not in approved.text
    assert (await browser.post(url + "/approve", data=target)).status_code == 409
    target["expected_version"] = "3"
    assert (await browser.post(url + "/approve", data=target)).status_code == 422
    assert "REQ-1" in (await browser.get("/projects/1/issues/1")).text
    revised = {**draft, **target, "kind": "НФТ", "criteria": "До 2 секунд", "links": ""}
    assert (await browser.post(url + "/revise", data=revised)).status_code == 303
    async with client(settings) as restarted:
        page = (await restarted.get(url)).text
        assert all(t in page for t in ("Черновик", "Утверждено", "Выгрузка CSV", "До 2 секунд",
                                        "&lt;хочу&gt;", 'href="/projects/1/issues/1"'))
        assert "REQ-1" not in (await restarted.get("/projects/1/issues/1")).text
        assert "Выгрузка CSV" not in (await restarted.get("/projects/2/requirements")).text


async def test_smart_goal_atomicity(web):
    browser, token, settings = web
    await browser.post("/projects", data={**token, **PROJECT})
    url = "/projects/1/requirements/goal"
    goal = {**token, "expected_version": "1", "specific": "Ускорить отчёты", "measurable": "2 секунды",
            "achievable": "Есть резерв", "relevant": "Сократить ожидание", "due": "2099-12-01"}
    for bad in ({"due": "2000-01-01"}, {"measurable": " "}):
        assert (await browser.post(url, data=goal | bad)).status_code == 422
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON domain_events
                      BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await browser.post(url, data=goal)
        assert db.execute("SELECT COUNT(*) FROM smart_goals").fetchone()[0] == 0
        db.execute("DROP TRIGGER fail")
    assert (await browser.post(url, data=goal)).status_code == 303
    assert (await browser.post(url, data=goal)).status_code == 409
    assert "Ускорить отчёты" in (await browser.get("/projects/1")).text


async def test_wbs_leaf_rollup_cycles_and_restart(web):
    browser, token, settings = web
    await browser.post("/projects", data={**token, **PROJECT, "methodology": "Kanban"})
    url = "/projects/1/wbs"

    async def post(action, version, status=200, **fields):
        response = await browser.post(url + "/" + action, headers={"HX-Request": "true"},
                                      data={**token, "expected_version": version, **fields})
        assert response.status_code == status
        assert "<body" not in response.text
        if status != 200:
            assert 'role="alert"' in response.text
        return response.text

    assert "Нет пакетов" in (await browser.get(url)).text
    await post("add", 1, title="Поставка", parent_id="")
    await post("expert", 2, node_id=1, minutes=999)
    await post("add", 3, title="Тесты", parent_id=1)
    await post("add", 4, title="Сборка", parent_id=1)
    await post("add", 5, title="Прогон", parent_id=2)
    await post("move", 6, 422, node_id=1, parent_id=4)
    await post("move", 6, 422, node_id=2, parent_id=2)
    await post("expert", 6, 422, node_id=1, minutes=2)
    await post("expert", 6, 422, node_id=4, minutes=-1)
    await post("analog", 6, 422, node_id=3, reference=" ", minutes=51, percent=150)
    await post("analog", 6, node_id=3, reference="Сборка v1", minutes=51, percent=150)
    await post("expert", 6, 409, node_id=4, minutes=2)
    error = await post("pert", 7, 422, node_id=4, optimistic=20, likely=10, pessimistic=60)
    assert '<h2>1.1.1 · Прогон</h2>' in error and 'name="likely" value="10"' in error
    page = await post("pert", 7, node_id=4, optimistic=10, likely=20, pessimistic=60)
    assert "Итого · 102 мин" in page and "1.1.1" in page
    page = await post("move", 8, node_id=4, parent_id="")
    assert "Без оценки · 1" in page
    await post("expert", 9, node_id=2, minutes=0)
    await post("analog", 10, 422, node_id=2, reference="Сборка", minutes=2**63 - 1, percent=200)
    assert (await browser.post(url + "/expert", data={"node_id": 2, "minutes": 5})).status_code == 403
    async with client(settings) as restarted:
        assert "Итого · 102 мин" in (await restarted.get(url)).text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM domain_events WHERE event_type LIKE 'wbs.%'").fetchone()[0] == 9


async def test_wbs_project_scope_unique_links_and_rollback(web):
    browser, token, settings = web
    url = "/projects/1/wbs"
    for pid, key in enumerate(("PM", "OTHER"), 1):
        await browser.post("/projects", data={**token, **PROJECT, "key": key})
        await browser.post(f"/projects/{pid}/issues", data={**token, **ISSUE})
        response = await browser.post(f"/projects/{pid}/wbs/add", data={
            **token, "expected_version": 1, "title": key, "parent_id": ""})
        assert response.status_code == 303
    fields = {**token, "expected_version": 2, "node_id": 1}
    for action, extra in [("move", {"parent_id": 2}), ("link", {"issue_id": 2}),
                          ("link", {"issue_id": 1, "node_id": 2})]:
        assert (await browser.post(url + "/" + action, data=fields | extra)).status_code == 422
    link = fields | {"issue_id": 1}
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON domain_events
                      BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await browser.post(url + "/link", data=link)
        db.execute("DROP TRIGGER fail")
        assert db.execute("SELECT COUNT(*) FROM wbs_issue_links").fetchone()[0] == 0
    assert (await browser.post(url + "/link", data=link)).status_code == 303
    assert 'href="/projects/1/issues/1"' in (await browser.get(url)).text
    assert (await browser.post(url + "/add", data={
        **token, "expected_version": 3, "title": "Второй пакет", "parent_id": ""})).status_code == 303
    link["expected_version"] = 4
    assert (await browser.post(url + "/link", data=link | {"node_id": 3})).status_code == 422
    assert (await browser.post(url + "/unlink", data=link | {"node_id": 3})).status_code == 422
    assert (await browser.post(url + "/unlink", data=link)).status_code == 303
    assert 'href="/projects/1/issues/1"' not in (await browser.get(url)).text


@pytest.mark.parametrize("headers", [{}, {"HX-Request": "true"}])
async def test_wbs_conflict_keeps_selected_package_and_latest_estimate(web, headers):
    browser, token, _ = web
    await browser.post("/projects", data={**token, **PROJECT})
    url = "/projects/1/wbs"
    for version, title in enumerate(("Первый", "Второй"), 1):
        response = await browser.post(url + "/add", data={
            **token, "expected_version": version, "title": title, "parent_id": ""})
        assert response.status_code == 303

    fields = {**token, "expected_version": 3, "node_id": 2}
    page = await browser.get(url + "?node=2")
    add_form = page.text.split('action="/projects/1/wbs/add"', 1)[1].split("</form>", 1)[0]
    assert 'name="node_id" value="2"' in add_form
    assert (await browser.post(url + "/expert", data=fields | {"minutes": 45})).status_code == 303
    for action, inputs in [("expert", {"minutes": 90}), ("add", {"title": "Новый", "parent_id": ""})]:
        conflict = await browser.post(url + "/" + action, headers=headers, data=fields | inputs)
        assert conflict.status_code == 409
        assert "<h2>2 · Второй</h2>" in conflict.text
        assert 'name="node_id" value="2"' in conflict.text
        assert 'name="expected_version" value="4"' in conflict.text
        assert 'name="minutes" value="45"' in conflict.text


async def test_cpm_schedule_scope_rollback_restart(web):
    browser, token, settings = web
    url = "/projects/1/cpm"
    for pid, key in enumerate(("PM", "OTHER"), 1):
        await browser.post("/projects", data={**token, **PROJECT, "key": key, "methodology": "Kanban"})
        for title in ("A", "B") if pid == 1 else ("X",):
            await browser.post(f"/projects/{pid}/issues", data={**token, **ISSUE, "title": title})
    assert "План пуст" in (await browser.get(url)).text

    async def post(action, version, status=200, **fields):
        response = await browser.post(url + "/" + action, headers={"HX-Request": "true"},
                                      data={**token, "expected_version": version, **fields})
        assert response.status_code == status
        assert "<body" not in response.text
        return response.text

    await post("duration", 1, 422, issue_id=3, days=1)
    await post("duration", 1, 422, issue_id=1, days="1.5")
    await post("duration", 1, issue_id=1, days=2)
    edge = dict(predecessor=1, successor=2, lag=1)
    await post("link", 2, 422, **edge)
    await post("duration", 2, issue_id=2, days=0)
    await post("link", 3, 422, **(edge | {"lag": -1}))
    await post("link", 3, 422, **(edge | {"successor": 3}))
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON domain_events
                      BEGIN SELECT RAISE(ABORT, 'audit failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="audit failed"):
            await post("link", 3, **edge)
        db.execute("DROP TRIGGER fail")
        assert db.execute("SELECT COUNT(*) FROM issue_dependencies").fetchone()[0] == 0
    page = await post("link", 3, **edge)
    assert "PM-1 → PM-2" in page and "Критическая связь" in page
    assert "Срок плана · 3" in page
    await post("link", 4, 422, **edge)
    assert "цикл" in await post("link", 4, 422, predecessor=2, successor=1, lag=0)
    await post("remove", 4, 422, issue_id=1)
    await post("duration", 3, 409, issue_id=1, days=5)
    assert (await browser.post(url + "/duration", data={
        **token, "expected_version": 4, "issue_id": 1, "days": 4})).status_code == 303
    async with client(settings) as restarted:
        assert "Срок плана · 5" in (await restarted.get(url)).text
    await post("unlink", 5, predecessor=1, successor=2)
    assert "Срок плана · 0" in await post("remove", 6, issue_id=1)
    with connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM domain_events WHERE event_type LIKE 'cpm.%'").fetchone()[0] == 6


async def test_cpm_upgrade_and_shared_issue_dependencies(tmp_path):
    from app.db.migrate import MIGRATIONS

    previous = tmp_path / "previous"
    previous.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:14]:
        (previous / script.name).write_bytes(script.read_bytes())
    settings = Settings(tmp_path)
    path = settings.database_path
    migrate(path, previous)
    async with client(settings) as browser:
        page = await browser.get("/projects")
        token = {"csrf": re.search('name="csrf" value="([^"]+)"', page.text)[1]}
        await browser.post("/projects", data={**token, **PROJECT})
        for title in ("A", "B", "C"):
            await browser.post("/projects/1/issues", data=token | ISSUE | {"title": title})
        with connect(path) as db:
            db.execute("INSERT INTO issue_dependencies VALUES (1, 2, 1)")
        existing = set(tmp_path.glob("*.bak"))
        script = MIGRATIONS / "015_cpm.sql"
        (previous / script.name).write_bytes(script.read_bytes())
        migrate(path, previous)
        backup, = set(tmp_path.glob("*.bak")) - existing
        with connect(backup) as source, connect(tmp_path / "restore.db") as restored:
            source.backup(restored)
            assert restored.execute("SELECT * FROM issue_dependencies").fetchall() == [(1, 2, 1)]
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        migrate(path)  # Exercise current issue forms on the current schema.
        url = "/projects/1/cpm"
        page = await browser.get(url)
        assert "PM-1 → PM-2 · FS +0" in page.text and "Срок плана" not in page.text
        for i in range(1, 4):
            assert (await browser.post(url + "/duration", data={
                **token, "expected_version": i, "issue_id": i, "days": 1})).status_code == 303
        assert (await browser.post(url + "/link", data={
            **token, "expected_version": 4, "predecessor": 3, "successor": 2, "lag": 2})).status_code == 303
        edit = "/projects/1/issues/2/details"
        data = {**token, "title": "B", "description": "", "priority": "Low", "acceptance_criteria": "",
                "labels": "", "parent_id": "", "predecessors": "3", "start_date": "", "due_date": ""}
        assert (await browser.post(edit, data=data | {"expected_version": 1})).status_code == 409
        assert (await browser.post(edit, data=data | {"expected_version": 2})).status_code == 303
        assert (await browser.post(url + "/remove", data={
            **token, "expected_version": 5, "issue_id": 1})).status_code == 409
        page = await browser.get(url)
        assert "PM-3 → PM-2 · FS +2" in page.text and "PM-1 → PM-2" not in page.text


async def test_cpm_remove_independent_issue_with_missing_linked_duration(web):
    browser, token, _ = web
    await browser.post("/projects", data=token | PROJECT)
    for title in ("A", "B", "C"):
        await browser.post("/projects/1/issues", data=token | ISSUE | {"title": title})
    details = dict(expected_version=1, title="B", description="", priority="Low", acceptance_criteria="",
                   labels="", parent_id="", predecessors="1", start_date="", due_date="")
    assert (await browser.post("/projects/1/issues/2/details", data=token | details)).status_code == 303
    url = "/projects/1/cpm"
    for version, issue_id in ((2, 1), (3, 3)):
        response = await browser.post(url + "/duration", data={
            **token, "expected_version": version, "issue_id": issue_id, "days": 0})
        assert response.status_code == 303

    page = await browser.get(url)
    assert "задайте длительность связанных задач · PM-2" in page.text
    assert "Срок плана" not in page.text and "Исключить PM-3" in page.text
    hx = {"HX-Request": "true"}
    data = token | {"expected_version": 4}
    blocked = await browser.post(url + "/remove", headers=hx, data=data | {"issue_id": 1})
    assert blocked.status_code == 422 and "Исключить PM-3" in blocked.text
    removed = await browser.post(url + "/remove", headers=hx, data=data | {"issue_id": 3})
    assert removed.status_code == 200 and "Исключить PM-3" not in removed.text
    assert "PM-1 → PM-2" in removed.text and "Срок плана" not in removed.text
    assert "Исключить PM-3" not in (await browser.get(url)).text


async def test_gantt_versions_scope_and_rollback(web):
    browser, token, settings = web
    from app.modules.planning.service import PlanningService

    service = PlanningService(settings.database_path)
    url = "/projects/1/gantt"
    save = url + "/baseline"
    for key in ("PM", "OTHER"):
        await browser.post("/projects", data=token | PROJECT | {"key": key, "methodology": "Kanban"})
    assert "Нет сроков" in (await browser.get(url)).text
    assert (await browser.post(save, data={"expected_version": 1})).status_code == 403
    assert (await browser.post(save, data=token | {"expected_version": 1})).status_code == 422
    for i, days in enumerate((2, 0), 1):
        await browser.post("/projects/1/issues", data=token | ISSUE)
        assert (await browser.post("/projects/1/cpm/duration", data={
            **token, "expected_version": i, "issue_id": i, "days": days})).status_code == 303
    edge = dict(predecessor=1, successor=2)
    assert (await browser.post("/projects/1/cpm/link", data={
        **token, **edge, "expected_version": 3, "lag": 1})).status_code == 303
    data = token | {"expected_version": 4}
    with connect(settings.database_path) as db:
        db.execute("""CREATE TRIGGER fail_link BEFORE INSERT ON gantt_links
                      BEGIN SELECT RAISE(ABORT, 'link failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="link failed"):
            await browser.post(save, data=data)
        db.execute("DROP TRIGGER fail_link")
        assert not db.execute("SELECT * FROM gantt_baselines").fetchall()
        assert not db.execute("SELECT * FROM domain_events WHERE event_type='gantt.baseline'").fetchall()
    result = await browser.post(save, headers=HX, data=data)
    assert result.status_code == 200 and result.headers["HX-Replace-Url"] == url + "?revision=1"
    assert "<html" not in result.text and "&lt;script&gt;" in result.text
    assert "PM-1 → PM-2" in result.text and "Критическая связь" in result.text and "◆" in result.text
    conflict = await browser.post(save, headers=HX, data=data)
    assert conflict.status_code == 409 and conflict.headers["HX-Replace-Url"] == url
    assert (await browser.get("/projects/2/gantt?revision=1")).status_code == 404
    original = service.gantt(1)["plan"]
    await browser.post("/projects/1/cpm/unlink", data={**token, **edge, "expected_version": 5})
    await browser.post("/projects/1/cpm/remove", data={**token, "issue_id": 2, "expected_version": 6})
    await browser.post("/projects/1/cpm/duration", data={**token, "issue_id": 1, "days": 5, "expected_version": 7})
    saved = await browser.post(save, data=token | {"expected_version": 8})
    assert saved.status_code == 303 and saved.headers["location"] == url + "?revision=2"
    async with client(settings) as restarted:
        old = await restarted.get(url + "?revision=1")
        assert "FS +1" in old.text and "FS +1" not in (await restarted.get(url)).text
        rows = service.gantt(1, 1)["rows"]
        assert rows[0]["baseline"]["finish"] == original[1]["finish"] != rows[0]["plan"]["finish"]
        assert rows[1]["plan"] is None and rows[1]["baseline"]["milestone"]
        assert rows[1]["baseline"]["links"] == [(1, 1, True)]


async def test_gantt_actual_reopen_phase_and_incomplete_plan(web):
    from app.modules.planning.service import PlanningService

    browser, token, settings = web
    service = PlanningService(settings.database_path)
    await browser.post("/projects", data=token | PROJECT | {"methodology": "Waterfall"})
    await browser.post("/projects/1/issues", data=token | ISSUE)
    await browser.post("/projects/1/cpm/duration", data={**token, "issue_id": 1, "days": 1, "expected_version": 1})
    day = service.gantt(1)["virtual_date"]
    assert service.gantt(1)["rows"][0]["actual"] is None
    for v, target in enumerate(("todo", "in_progress", "code_review", "qa", "done", "in_progress"), 1):
        if target == "done":
            with connect(settings.database_path) as db:
                db.execute("UPDATE workspaces SET virtual_date='2099-01-01'")
        assert (await browser.post("/projects/1/issues/1/move", data={
            **token, "expected_version": v, "target": target})).status_code == 303
        if v >= 2:
            actual = service.gantt(1)["rows"][0]["actual"]
            assert actual["start"] == day
            assert actual["finish"] == ("2099-01-01" if target == "done" else None)

    steps = [("add", dict(name="Анализ", milestone="ТЗ", criteria="Акт", due="2099-02-01")),
             ("baseline", {}), ("request", dict(position=1, due="2099-02-10", reason="Сдвиг")),
             ("approve", dict(position=1)), ("gate", dict(position=1, evidence="Акт"))]
    for v, (action, fields) in enumerate(steps, 1):
        assert (await browser.post("/projects/1/phases/" + action, data={
            **token, "expected_version": v, **fields})).status_code == 303
    phase = service.gantt(1)["rows"][-1]
    assert phase["baseline"]["start"] == "2099-02-01"
    assert phase["plan"]["start"] == "2099-02-10"
    assert phase["actual"]["start"] == "2099-01-01"
    await browser.post("/projects/1/issues", data=token | ISSUE)
    details = dict(expected_version=1, title="B", description="", priority="Low", acceptance_criteria="",
                   labels="", parent_id="", predecessors="1", start_date="", due_date="")
    await browser.post("/projects/1/issues/2/details", data=token | details)
    result = await browser.post("/projects/1/gantt/baseline", headers=HX, data=token | {"expected_version": 3})
    assert result.status_code == 422 and "Проверьте длительности" in result.text and "ТЗ" in result.text
    assert "без окончания" in result.text


async def test_gantt_upgrade_and_restore(tmp_path):
    from app.db.migrate import MIGRATIONS

    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:15]:
        (scripts / script.name).write_bytes(script.read_bytes())
    settings = Settings(tmp_path)
    migrate(settings.database_path, scripts)
    async with client(settings) as browser:
        page = await browser.get("/projects")
        token = {"csrf": re.search('name="csrf" value="([^"]+)"', page.text)[1]}
        await browser.post("/projects", data=token | PROJECT)
        await browser.post("/projects/1/issues", data=token | ISSUE)
        await browser.post("/projects/1/cpm/duration", data={**token, "expected_version": 1, "issue_id": 1, "days": 3})
        before = set(tmp_path.glob("*.bak"))
        script = MIGRATIONS / "016_gantt.sql"
        (scripts / script.name).write_bytes(script.read_bytes())
        migrate(settings.database_path, scripts)
        backup, = set(tmp_path.glob("*.bak")) - before
        with connect(backup) as source, connect(tmp_path / "restored.db") as restored:
            source.backup(restored)
            assert restored.execute("SELECT days FROM issue_durations").fetchone() == (3,)
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert not restored.execute("PRAGMA foreign_key_check").fetchall()
        migrate(settings.database_path)  # Current Gantt reads calendar exceptions from 018.
        assert "Критический путь · PM-1" in (await browser.get("/projects/1/gantt")).text


async def test_gantt_linked_actuals_without_durations_or_baseline(web):
    browser, token, settings = web
    await browser.post("/projects", data=token | PROJECT)
    for title in ("A", "B", "C"):
        await browser.post("/projects/1/issues", data=token | ISSUE | {"title": title})
    details = dict(expected_version=1, title="B", description="", priority="Low", acceptance_criteria="",
                   labels="", parent_id="", predecessors="1", start_date="", due_date="")
    assert (await browser.post("/projects/1/issues/2/details", data=token | details)).status_code == 303
    with connect(settings.database_path) as db:
        db.execute("UPDATE workspaces SET virtual_date='2099-01-05'")
    for number, version in ((1, 1), (2, 2), (3, 1)):
        moves = ["todo", "in_progress"]
        if number == 1:
            moves.extend(["code_review", "qa", "done"])
        for v, target in enumerate(moves, version):
            if target == "done":
                with connect(settings.database_path) as db:
                    db.execute("UPDATE workspaces SET virtual_date='2099-01-06'")
            response = await browser.post(f"/projects/1/issues/{number}/move", data={
                **token, "expected_version": v, "target": target})
            assert response.status_code == 303
    page = await browser.get("/projects/1/gantt")
    assert "Проверьте длительности" in page.text and "Критический путь" not in page.text
    assert "PM-1" in page.text and "2099-01-05 — 2099-01-06" in page.text
    assert "PM-2" in page.text and "2099-01-06 · без окончания" in page.text
    assert "PM-3" not in page.text


@pytest.mark.parametrize("headers", [{}, HX])
async def test_gantt_preserves_selected_revision_on_errors(web, headers):
    browser, token, _ = web
    url = "/projects/1/gantt"
    await browser.post("/projects", data=token | PROJECT)
    await browser.post("/projects/1/issues", data=token | ISSUE)
    for v, days in ((1, 0), (3, 4)):
        assert (await browser.post("/projects/1/cpm/duration", data={
            **token, "expected_version": v, "issue_id": 1, "days": days})).status_code == 303
        assert (await browser.post(url + "/baseline", data=token | {"expected_version": v + 1})).status_code == 303
    selected = url + "?revision=1"
    form = url + "/baseline?revision=1"
    page = await browser.get(selected)
    assert f'action="{form}" hx-post="{form}"' in page.text
    for version, status in ((4, 409), ("bad", 422)):
        result = await browser.post(form, headers=headers, data=token | {"expected_version": version})
        assert result.status_code == status
        assert f'href="{selected}" aria-current="page"' in result.text
        assert re.search(r"База ·\s+◆", result.text) and "Версия 3" not in result.text
        assert f'action="{form}" hx-post="{form}"' in result.text
        if headers:
            assert result.headers["HX-Replace-Url"] == selected
    assert (await browser.post(url + "/baseline?revision=99", data=token | {"expected_version": 5})).status_code == 404
    assert "Версия 3" not in (await browser.get(url)).text
    await browser.post("/projects/1/cpm/remove", data={**token, "expected_version": 5, "issue_id": 1})
    empty = await browser.post(form, headers=headers, data=token | {"expected_version": 6})
    assert empty.status_code == 422 and f'href="{selected}" aria-current="page"' in empty.text
    assert "Добавьте задачи в план CPM" in empty.text


PROFILE = dict(name="Тест <QA>", role="QA Lead", seniority="Senior", skills="API, SQL, API",
               persona="Любит примеры <script>", rate="1234,05", productivity=110, morale=80, fatigue=95)


async def test_team_shared_profile_membership_and_restart(web):
    browser, token, settings = web
    for key in ("PM", "OTHER"):
        await browser.post("/projects", data=token | PROJECT | {"key": key})
    team = "/projects/1/team"
    other = "/projects/2/team"
    assert team in (await browser.get("/projects/1")).text
    assert "Создать компанию" in (await browser.get(team)).text
    assert (await browser.post(team + "/company", data={**token, "expected_version": 1, "name": "Студия"})).status_code == 303
    created = await browser.post(team + "/create", headers=HX, data={**token, **PROFILE, "expected_version": 2})
    assert created.status_code == 200 and "<html" not in created.text
    assert "Тест &lt;QA&gt;" in created.text and "1234,05" in created.text
    assert "API, SQL, API" not in created.text and "API, SQL" in created.text
    assert "Тест &lt;QA&gt;" not in (await browser.get(other)).text
    assert "Тест &lt;QA&gt;" in (await browser.get(other + "?scope=company")).text
    target = {**token, "employee_id": 1, "expected_version": 3}
    assert (await browser.post(team + "/join", data=target)).status_code == 422
    assert (await browser.post(other + "/join", data=target)).status_code == 303
    invalid = await browser.post(team + "/edit", headers=HX, data={**target, **PROFILE, "rate": "1.555"})
    assert invalid.status_code == 422
    assert 'name="expected_version" value="3"' in invalid.text.split("<dialog")[1]
    stale = await browser.post(team + "/edit", headers=HX, data={**target, **PROFILE, "rate": "1"})
    assert stale.status_code == 409 and 'value="1234,05"' in stale.text
    updated = {**target, **PROFILE, "expected_version": 4, "rate": "0.01", "role": "BE"}
    assert (await browser.post(team + "/edit", data=updated)).status_code == 303
    assert "Тест &lt;QA&gt;" not in (await browser.get(other + "?role=QA")).text
    assert (await browser.post(team + "/leave", data=target | {"expected_version": 5})).status_code == 303
    async with client(settings) as restarted:
        assert "Тест &lt;QA&gt;" not in (await restarted.get(team)).text
        page = await restarted.get(other + "?employee=1")
        assert "Студия" in page.text and "0,01" in page.text and "&lt;script&gt;" in page.text
        assert 'value="BE" selected' in page.text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT rate_kopecks FROM employees").fetchall() == [(1,)]
        assert db.execute("SELECT project_id FROM project_members WHERE left_event IS NULL").fetchall() == [(2,)]
        assert db.execute("SELECT count(*) FROM domain_events WHERE event_type LIKE 'company.%'").fetchone() == (5,)


async def test_team_validation_history_and_atomicity(web):
    browser, token, settings = web
    await browser.post("/projects", data=token | PROJECT)
    team = "/projects/1/team"
    first = token | {"expected_version": 1}
    assert (await browser.post(team + "/company", data={"name": "X", "expected_version": 1})).status_code == 403
    assert (await browser.post(team + "/create", data=first | PROFILE)).status_code == 422
    assert (await browser.post(team + "/company", data=first | {"name": "X"})).status_code == 303
    create = token | PROFILE | {"expected_version": 2}
    for invalid in ({"role": "unknown"}, {"name": " "}, {"rate": "-1"}, {"rate": "1.005"},
                    {"rate": "92233720368547758.08"}, {"productivity": 141}, {"morale": "9.0"},
                    {"fatigue": 49}, {"skills": "A" * 81}, {"workspace_id": 2}):
        response = await browser.post(team + "/create", headers=HX, data=create | invalid)
        assert response.status_code == 422 and "<dialog" in response.text and 'role="alert"' in response.text
    assert (await browser.post(team + "/create?scope=bad", headers=HX, data=create)).status_code == 404
    with connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM employees").fetchone() == (0,)
        db.execute("""CREATE TRIGGER fail_member BEFORE INSERT ON project_members
                      BEGIN SELECT RAISE(ABORT, 'membership failed'); END""")
        with pytest.raises(sqlite3.IntegrityError, match="membership failed"):
            await browser.post(team + "/create", data=create)
        db.execute("DROP TRIGGER fail_member")
        assert not db.execute("SELECT * FROM employees").fetchall()
        assert not db.execute("SELECT * FROM domain_events WHERE event_type='company.create'").fetchall()
    assert (await browser.post(team + "/create", data=create)).status_code == 303
    assert (await browser.post(team + "/create", data=create)).status_code == 409
    assert (await browser.get(team + "?employee=999")).status_code == 404

    async def change(action, version, status=200, eid=1):
        response = await browser.post(team + "/" + action + "?scope=company", headers=HX,
                                      data={**token, "expected_version": version, "employee_id": eid})
        assert response.status_code == status
        return response.text

    await change("join", 3, 422, 999)
    await change("deactivate", 3, 422)
    await change("leave", 3)
    await change("leave", 4, 422)
    assert "Неактивен" in await change("deactivate", 4)
    await change("join", 5, 422)
    await change("activate", 5)
    await change("join", 6)
    with connect(settings.database_path) as db:
        rows = db.execute("SELECT joined_event,left_event FROM project_members ORDER BY joined_event").fetchall()
        assert len(rows) == 2 and rows[0][0] < rows[0][1] < rows[1][0] and rows[1][1] is None
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


async def test_company_upgrade_restore_and_workspace_boundary(tmp_path):
    from app.db.migrate import MIGRATIONS

    scripts = tmp_path / "previous"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:16]:
        (scripts / script.name).write_bytes(script.read_bytes())
    settings = Settings(tmp_path)
    migrate(settings.database_path, scripts)
    async with client(settings) as browser:
        page = await browser.get("/projects")
        token = {"csrf": re.search('name="csrf" value="([^"]+)"', page.text)[1]}
        await browser.post("/projects", data=token | PROJECT)
        before = set(tmp_path.glob("*.bak"))
        script = MIGRATIONS / "017_company.sql"
        (scripts / script.name).write_bytes(script.read_bytes())
        migrate(settings.database_path, scripts)
        backup, = set(tmp_path.glob("*.bak")) - before
        with connect(backup) as source, connect(tmp_path / "restore.db") as restored:
            source.backup(restored)
            assert restored.execute("SELECT key FROM projects").fetchall() == [("PM",)]
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert not restored.execute("PRAGMA foreign_key_check").fetchall()
        migrate(settings.database_path)  # Team also reads daily capacity.
        team = "/projects/1/team"
        await browser.post(team + "/company", data={**token, "expected_version": 1, "name": "X"})
        with connect(settings.database_path) as db:
            db.execute("INSERT INTO workspaces(id,name) VALUES (2,'OTHER')")
            db.execute("INSERT INTO companies(workspace_id,name,version) VALUES (2,'OTHER',2)")
            db.execute("""INSERT INTO employees(workspace_id,name,role,seniority,persona,rate_kopecks,
                          productivity,morale,fatigue) VALUES (2,'PRIVATE','QA','Junior','',0,100,100,100)""")
        assert "PRIVATE" not in (await browser.get(team + "?scope=company")).text
        assert (await browser.get(team + "?employee=1")).status_code == 404
        data = token | {"employee_id": 1, "expected_version": 2}
        assert (await browser.post(team + "/join", data=data)).status_code == 422
        assert (await browser.post(team + "/edit", data=data | PROFILE)).status_code == 422


async def test_team_role_catalog_and_rate_boundaries(web):
    from app.modules.company.schemas import ROLES

    browser, token, settings = web
    await browser.post("/projects", data=token | PROJECT)
    team = "/projects/1/team"
    await browser.post(team + "/company", data={**token, "expected_version": 1, "name": "X"})
    for version, role in enumerate(ROLES, 2):
        data = {**token, **PROFILE, "expected_version": version, "role": role,
                "rate": "0" if version == 2 else "92233720368547758.07"}
        assert (await browser.post(team + "/create", data=data)).status_code == 303
    with connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(DISTINCT role),MIN(rate_kopecks),MAX(rate_kopecks) FROM employees").fetchone() == (
            18, 0, 2**63 - 1)


@pytest.mark.parametrize("headers", [{}, HX])
async def test_team_conflict_keeps_draft_for_explicit_retry(web, headers):
    browser, token, _ = web
    await browser.post("/projects", data=token | PROJECT)
    team = "/projects/1/team"
    await browser.post(team + "/company", data=token | dict(name="X", expected_version=1))
    await browser.post(team + "/create", data=token | PROFILE | dict(expected_version=2))
    edit = token | PROFILE | dict(employee_id=1, expected_version=3)
    await browser.post(team + "/edit", data=edit | dict(name="Актуальное", rate="900"))
    draft = edit | dict(name="Черновик", persona="<draft>", rate="777")
    conflict = await browser.post(team + "/edit", data=draft, headers=headers)
    assert conflict.status_code == 409
    current, form = conflict.text.split('action="/projects/1/team/edit?')
    assert 'value="Актуальное"' in current and 'value="900,00"' in current
    assert 'value="Черновик"' in form and '&lt;draft&gt;' in form and 'value="777"' in form
    assert 'name="expected_version" value="4"' in form
    assert 'value="Актуальное"' in (await browser.get(team + "?employee=1")).text
    saved = await browser.post(team + "/edit", data=draft | dict(expected_version=4), headers=headers)
    assert saved.status_code == (200 if headers else 303)
    assert 'value="Черновик"' in (await browser.get(team + "?employee=1")).text


@pytest.mark.parametrize("headers", [{}, HX])
async def test_team_create_visible_under_role_filter(web, headers):
    browser, token, _ = web
    await browser.post("/projects", data=token | PROJECT)
    team = "/projects/1/team"
    await browser.post(team + "/company", data=token | dict(name="X", expected_version=1))
    for version, role in enumerate(("BE", "QA"), 2):
        data = token | PROFILE | dict(role=role, expected_version=version, name="Новый " + role)
        result = await browser.post(team + "/create?scope=company&role=QA", data=data, headers=headers)
        url = result.headers["HX-Replace-Url" if headers else "location"]
        assert "scope=company" in url and ("role=QA" in url) == (role == "QA")
        page = result if headers else await browser.get(url)
        assert 'role="status"' in page.text and "Добавлен в команду" in page.text
        assert "Новый " + role in page.text.split("<tbody>")[1]


async def calendar_setup(browser, token, settings):
    with connect(settings.database_path) as db:
        db.execute("""INSERT INTO workspaces(id,name,virtual_date) VALUES (1,'NIRA','2032-05-03')
                      ON CONFLICT(id) DO UPDATE SET virtual_date='2032-05-03'""")
    for key in ("PM", "APP"):
        await browser.post("/projects", data=token | PROJECT | dict(key=key))
    await browser.post("/projects/1/team/company", data=token | dict(name="Студия", expected_version=1))
    await browser.post("/projects/1/team/create", data=token | PROFILE | dict(expected_version=2))
    await browser.post("/projects/2/team/join", data=token | dict(employee_id=1, expected_version=3))


async def test_calendar_shared_minutes(web):
    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    day = "2032-05-03"
    query = "?day=" + day + "&employee=1"
    base = "/projects/1/calendar"
    assert (await browser.get(base + query)).status_code == 200
    assert (await browser.post(base + "/workday" + query, data={"minutes": 10})).status_code == 403

    async def change(kind, minutes, version, status=200, pid=1, **extra):
        data = token | dict(minutes=minutes, expected_version=version) | extra
        result = await browser.post(f"/projects/{pid}/calendar/{kind}" + query, data=data, headers=HX)
        assert result.status_code == status and "<html" not in result.text
        return result.text

    await change("workday", 420, 4)
    await change("vacation", 90, 5, until="2032-05-04")
    await change("meeting", 60, 6, start="09:30")
    await change("meeting", 60, 6, 409, start="09:30")
    await change("meeting", 30, 7, 422, pid=2, start="10:00")
    await change("other", 30, 7)
    await change("overtime", 45, 8)
    await change("allocation", 200, 9)
    assert "Перегрузка" in await change("allocation", 86, 10, 422, pid=2)
    await change("allocation", 85, 10, pid=2)
    await change("workday", 0, 11, 422)
    await change("sick", 1, 11, 422)
    for bad in ("1.5", "-1", "1441"):
        await change("allocation", bad, 11, 422)
    from app.modules.company.service import CompanyService
    service = CompanyService(settings.database_path)
    assert service.availability(1, day)["free"] == 0
    assert service.availability(1, day)["available"] == 285
    assert service.availability(1, "2032-05-04")["available"] == 390
    assert service.availability(1, "2032-05-08")["available"] == 0
    async with client(settings) as restarted:
        page = await restarted.get("/projects/2/calendar" + query)
        assert "285" in page.text and "09:30" in page.text and "Отпуск" in page.text
    leave = token | dict(employee_id=1, expected_version=11)
    assert (await browser.post("/projects/2/team/leave", data=leave)).status_code == 422
    await change("allocation", 0, 11, pid=2)
    assert (await browser.post("/projects/2/team/leave", data=leave | dict(expected_version=12))).status_code == 303
    await change("allocation", 1, 13, 422, pid=2)
    await change("meeting", 0, 13, start="09:30")
    assert service.availability(1, day)["free"] == 145


async def test_calendar_upgrade_gantt_and_atomic_range(tmp_path):
    from app.db.migrate import MIGRATIONS
    from app.modules.planning.service import PlanningService

    scripts = tmp_path / "previous"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:17]:
        (scripts / script.name).write_bytes(script.read_bytes())
    settings = Settings(tmp_path)
    migrate(settings.database_path, scripts)
    async with client(settings) as browser:
        page = await browser.get("/projects")
        token = {"csrf": re.search('name="csrf" value="([^"]+)"', page.text)[1]}
        await calendar_setup(browser, token, settings)
        legacy = await browser.get("/")
        assert legacy.status_code == 303 and legacy.headers["location"] == "/projects"
        partial = await browser.get("/", headers=HX)
        assert partial.headers["HX-Replace-Url"] == "/projects" and "План" in partial.text
        before = set(tmp_path.glob("*.bak"))
        script = MIGRATIONS / "018_capacity.sql"
        (scripts / script.name).write_bytes(script.read_bytes())
        migrate(settings.database_path, scripts)
        backup, = set(tmp_path.glob("*.bak")) - before
        with connect(backup) as source, connect(tmp_path / "restore.db") as restored:
            source.backup(restored)
            assert restored.execute("SELECT COUNT(*) FROM project_members").fetchone() == (2,)
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert not restored.execute("PRAGMA foreign_key_check").fetchall()
        await browser.post("/projects/1/issues", data=token | ISSUE)
        await browser.post("/projects/1/cpm/duration", data=token | dict(expected_version=1, issue_id=1, days=1))
        service = PlanningService(settings.database_path)
        service.capture_baseline(1, dict(expected_version=2))
        base = "/projects/2/calendar"
        workday = base + "/workday?day=2032-05-03&view=month"
        result = await browser.post(workday, data=token | dict(expected_version=4, minutes=0))
        assert result.status_code == 303 and "view=month" in result.headers["location"]
        assert "Нерабочий день" in (await browser.get(result.headers["location"])).text
        row = service.gantt(1)["rows"][0]
        assert row["plan"]["start"] == "2032-05-04" and row["baseline"]["start"] == "2032-05-03"
        stale = await browser.post("/projects/1/gantt/baseline", data=token | dict(expected_version=3))
        assert stale.status_code == 409
        url = base + "/vacation?day=2032-05-04&employee=1"
        data = token | dict(expected_version=5, minutes=480, until="2032-05-06")
        assert (await browser.post(url, data=data | dict(until="2032-05-01"))).status_code == 422
        assert (await browser.post(url, data=data | dict(until="2032-02-31"))).status_code == 422
        assert (await browser.post(url.replace("05-04", "05-02"), data=data)).status_code == 422
        with connect(settings.database_path) as db:
            db.execute("""CREATE TRIGGER fail_day BEFORE INSERT ON capacity_entries WHEN NEW.day='2032-05-05'
                          BEGIN SELECT RAISE(ABORT, 'day failed'); END""")
            with pytest.raises(sqlite3.IntegrityError, match="day failed"):
                await browser.post(url, data=data)
            assert not db.execute("SELECT * FROM capacity_entries").fetchall()
            assert db.execute("SELECT version FROM companies").fetchone() == (5,)
            assert not db.execute("SELECT * FROM domain_events WHERE event_type='calendar.vacation'").fetchall()
            assert not db.execute("PRAGMA foreign_key_check").fetchall()


async def test_calendar_filters_boundaries_and_repeat(web):
    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    base = "/projects/1/calendar"
    query = "?day=2032-05-08&view=month&employee=1"
    form = token | dict(expected_version=4, minutes=120)
    assert (await browser.post(base + "/overtime" + query + "&event=bad", data=form)).status_code == 404
    assert (await browser.post(base + "/overtime" + query, data=form)).status_code == 303
    form.update(expected_version=5, minutes=121)
    assert (await browser.post(base + "/allocation" + query, data=form)).status_code == 422
    form["minutes"] = 120
    assert (await browser.post(base + "/allocation" + query, data=form)).status_code == 303
    weekday = query.replace("05-08", "05-03")
    form.update(expected_version=6, start="23:30")
    meeting = base + "/meeting" + weekday + "&event=meeting"
    assert (await browser.post(meeting, data=form)).status_code == 422
    form.update(start="09:00")
    assert (await browser.post(meeting, data=form)).status_code == 303
    form.update(expected_version=7)
    result = await browser.post(meeting, data=form, headers=HX)
    assert result.status_code == 200 and result.headers["HX-Replace-Url"].endswith("&employee=1")
    assert "&event=meeting" in result.headers["HX-Replace-Url"]
    assert result.text.count("09:00") == 1 and "2032-05-31" in result.text
    assert "Согласованная переработка · 120 мин" not in result.text
    assert "360 / 0" in (await browser.get("/projects/1/team")).text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT virtual_date FROM workspaces WHERE id=1").fetchone() == ("2032-05-03",)
        assert db.execute("SELECT SUM(minutes) FROM capacity_entries WHERE kind='meeting'").fetchone() == (120,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


async def test_calendar_company_change_checks_other_teams_and_rollback(web):
    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    base = "/projects/1/calendar"
    day = "?day=2032-05-03"
    await browser.post("/projects/2/team/create", data=token | PROFILE | dict(expected_version=4, name="Другой"))
    reserved = token | dict(expected_version=5, minutes=480)
    assert (await browser.post(base + "/allocation" + day + "&employee=2", data=reserved)).status_code == 422
    assert (await browser.post("/projects/2/calendar/allocation" + day + "&employee=2", data=reserved)).status_code == 303
    with connect(settings.database_path) as db:
        versions = db.execute("SELECT id,version FROM projects ORDER BY id").fetchall()
        result = await browser.post(base + "/workday" + day, data=token | dict(expected_version=6, minutes=0))
        assert result.status_code == 422 and "Перегрузка на 480 мин" in result.text
        assert db.execute("SELECT id,version FROM projects ORDER BY id").fetchall() == versions
        assert not db.execute("SELECT * FROM calendar_days").fetchall()
        assert db.execute("SELECT version FROM companies").fetchone() == (6,)
        assert not db.execute("SELECT * FROM domain_events WHERE event_type='calendar.workday'").fetchall()


@pytest.mark.parametrize("kind", ["other", "overtime"])
async def test_calendar_last_membership(web, kind):
    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    path = "/calendar/" + kind + "?day=2032-05-04&employee=1"
    form = token | dict(expected_version=4, minutes=60)
    assert (await browser.post("/projects/1" + path, data=form)).status_code == 303
    leave = token | dict(employee_id=1, expected_version=5)
    assert (await browser.post("/projects/1/team/leave", data=leave)).status_code == 303
    url = "/projects/2/team/leave"
    result = await browser.post(url, data=leave | dict(expected_version=6))
    assert result.status_code == 422 and "2032-05-04" in result.text
    cancel = token | dict(expected_version=6, minutes=0)
    assert (await browser.post("/projects/2" + path, data=cancel)).status_code == 303
    assert (await browser.post(url, data=leave | dict(expected_version=7))).status_code == 303
    holiday = "/projects/2/calendar/workday?day=2032-05-04"
    assert (await browser.post(holiday, data=cancel | dict(expected_version=8))).status_code == 303


async def test_calendar_combined_deficit(web):
    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    path = "/projects/1/calendar/{}?day=2032-05-03&employee=1"
    for version, kind in enumerate(("other", "allocation"), 4):
        form = token | dict(expected_version=version, minutes=240)
        assert (await browser.post(path.format(kind), data=form)).status_code == 303
    form = token | dict(expected_version=6, minutes=360)
    result = await browser.post(path.format("vacation"), data=form)
    assert result.status_code == 422 and "Перегрузка на 360 мин" in result.text


@pytest.mark.parametrize("kind,extra,headers", [
    ("meeting", {"start": "12:45"}, HX),
    ("vacation", {"until": "2032-05-06"}, {}),
])
async def test_calendar_conflict_draft(web, kind, extra, headers):
    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    url = f"/projects/1/calendar/{kind}?day=2032-05-03&employee=1"
    form = token | dict(expected_version=3, minutes=75) | extra
    result = await browser.post(url, data=form, headers=headers)
    assert result.status_code == 409
    draft = result.text.split("<details open>")[-1].split("</details>")[0]
    assert f"/calendar/{kind}?" in draft and 'name="expected_version" value="4"' in draft
    assert 'value="75"' in draft and f'value="{next(iter(extra.values()))}"' in draft
    assert (await browser.post(url, data=form | dict(expected_version=4))).status_code == 303


async def preview_saas(browser):
    response = await browser.get("/scenarios/saas")
    assert response.status_code == 200 and "SaaS" in response.text
    return {"preview": re.search('name="preview" value="([^"]+)"', response.text)[1]}


async def test_saas_offline(web):
    browser, token, settings = web
    url = "/scenarios/saas"
    assert url in (await browser.get("/projects")).text
    form = await preview_saas(browser)
    with connect(settings.database_path) as db:
        assert not db.execute("SELECT id FROM projects").fetchall()
        assert not db.execute("SELECT id FROM scenarios").fetchall()
    assert (await browser.post(url, data=form)).status_code == 403
    form.update(token)
    assert (await browser.post(url, data=form | {"seed": "1"})).status_code == 422
    result = await browser.post(url, data=form, headers=HX)
    assert result.status_code == 200 and result.headers["HX-Push-Url"] == "/projects/1"
    assert "SAAS-3" in result.text
    assert (await browser.post(url, data=form)).status_code == 409
    async with client(settings) as restarted:
        assert "SAAS-3" in (await restarted.get("/projects/1")).text
        assert "Лада" in (await restarted.get("/projects/1/team")).text
    with connect(settings.database_path) as db:
        seed, day, raw = db.execute("""SELECT seed,start_day,template_json FROM scenario_instances i
                                      JOIN scenarios s ON s.id=i.scenario_id""").fetchone()
        assert seed == json.loads(raw)["seed"] == 26001
        assert day == "2032-05-03"
        assert db.execute("SELECT COUNT(*) FROM project_members").fetchone() == (3,)
        assert db.execute("SELECT COUNT(*) FROM domain_events WHERE event_type='issue.created'").fetchone() == (3,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


async def test_saas_stale_and_rollback(web):
    browser, token, settings = web
    url = "/scenarios/saas"
    stale = token | await preview_saas(browser)
    await browser.post("/projects", data=token | PROJECT)
    await browser.post("/projects/1/team/company", data=token | dict(name="Студия", expected_version=1))
    with connect(settings.database_path) as db:
        db.execute("UPDATE workspaces SET virtual_date='2034-01-02'")
        assert (await browser.post(url, data=stale)).status_code == 409
        form = token | await preview_saas(browser)
        db.execute("""CREATE TRIGGER fail_instance BEFORE INSERT ON scenario_instances
                      BEGIN SELECT RAISE(ABORT, 'instance failed'); END""")
        before = db.execute("SELECT COUNT(*) FROM domain_events").fetchone()
        with pytest.raises(sqlite3.IntegrityError, match="instance failed"):
            await browser.post(url, data=form)
        assert before == db.execute("SELECT COUNT(*) FROM domain_events").fetchone()
        for table in ("scenarios", "employees", "issues"):
            assert not db.execute(f"SELECT * FROM {table}").fetchall()
        assert db.execute("SELECT id FROM projects").fetchall() == [(1,)]
        db.execute("DROP TRIGGER fail_instance")
        result = await browser.post(url, data=form)
        assert result.status_code == 303 and result.headers["location"] == "/projects/2"
        assert db.execute("SELECT name FROM companies").fetchone() == ("Студия",)
        assert db.execute("SELECT start_day FROM scenario_instances").fetchone() == ("2034-01-02",)


async def test_saas_template_change(web, tmp_path, monkeypatch):
    from app.modules.simulation import service

    browser, token, settings = web
    url = "/scenarios/saas"
    form = token | await preview_saas(browser)
    template = tmp_path / "saas.json"
    changed = json.loads(service.SAAS.read_bytes())
    changed["project"]["goal"] = "<script>unsafe()</script>"
    template.write_text(json.dumps(changed))
    monkeypatch.setattr(service, "SAAS", template)
    result = await browser.post(url, data=form, headers=HX)
    assert result.status_code == 409 and "&lt;script&gt;unsafe()" in result.text
    template.write_text("{")
    assert (await browser.get(url)).status_code == 422
    assert (await browser.post(url, data=form)).status_code == 422
    with connect(settings.database_path) as db:
        assert not db.execute("SELECT id FROM projects").fetchall()


async def test_day_advance_http(web):
    browser, token, settings = web
    url = "/simulation/advance"
    assert url not in (await browser.get("/projects")).text
    await browser.post("/scenarios/saas", data=token | await preview_saas(browser))
    page = (await browser.get("/projects")).text
    assert url in page and 'name="expected_day" value="2032-05-03"' in page
    key = re.search('name="command_id" value="([^"]+)"', page)[1]
    form = dict(expected_day="2032-05-03", command_id=key)
    assert (await browser.post(url, data=form)).status_code == 403
    form.update(token)
    for extra in (dict(workspace_id=1), dict(command_id=""), dict(expected_day="wrong")):
        invalid = await browser.post(url, data=form | extra, headers=HX)
        assert invalid.status_code == 422 and 'role="alert"' in invalid.text
    result = await browser.post(url, data=form, headers=HX)
    assert result.status_code == 200 and "<html" not in result.text
    assert 'name="expected_day" value="2032-05-04"' in result.text
    stale = await browser.post(url, data=form | dict(command_id="other"), headers=HX)
    assert stale.status_code == 409 and "День уже закрыт" in stale.text
    async with client(settings) as restarted:
        # A fresh app has a new CSRF token, but the same persisted command.
        page = (await restarted.get("/projects")).text
        form["csrf"] = re.search('name="csrf" value="([^"]+)"', page)[1]
        retry = await restarted.post(url, data=form)
        assert retry.status_code == 303 and retry.headers["location"] == "/projects"
        assert 'datetime="2032-05-04"' in (await restarted.get("/projects")).text


async def test_day_keeps_project_draft_on_success_and_conflict(web):
    browser, token, settings = web
    await browser.post("/scenarios/saas", data=token | await preview_saas(browser))
    url = "/simulation/advance"
    page = (await browser.get("/projects")).text
    assert 'id="project-draft"' in page and "hx-preserve" not in page
    day = dict(expected_day="2032-05-03", command_id="first")
    for key, status in [("first", 200), ("second", 409)]:
        result = await browser.post(url, data=token | day | dict(command_id=key), headers=HX)
        assert result.status_code == status
        assert 'id="project-draft" hx-preserve' in result.text
        assert 'name="expected_day" value="2032-05-04"' in result.text
    # Ordinary project validation must replace the draft with field errors.
    invalid = await browser.post("/projects", data=token | PROJECT | dict(key="!"), headers=HX)
    assert invalid.status_code == 422 and "hx-preserve" not in invalid.text
    assert "Начните с латинской буквы" in invalid.text


async def test_day_native_project_draft(web):
    browser, token, settings = web
    await browser.post("/scenarios/saas", data=token | await preview_saas(browser))
    page = (await browser.get("/projects")).text
    command = re.search('name="advance" value="([^"]+)"', page)[1]
    draft = dict(name='Тест "А"', key="?", methodology="Hybrid", goal="<текст>")
    form = token | draft | dict(advance=command)
    url = "/simulation/advance"
    assert (await browser.post(url, data=form | dict(workspace_id=1))).status_code == 422
    for value, status in [(command, 200), ("2032-05-03:other", 409)]:
        response = await browser.post(url, data=form | dict(advance=value))
        assert response.status_code == status
        assert 'name="expected_day" value="2032-05-04"' in response.text
        assert 'value="Тест &#34;А&#34;"' in response.text and 'value="?"' in response.text
        assert '<option selected>Hybrid</option>' in response.text and '&lt;текст&gt;' in response.text
        assert "Проверьте поля формы" not in response.text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM projects").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM simulation_day_runs").fetchone() == (1,)


async def test_work_plan_form_roles_conflicts_and_day(web):
    from app.modules.simulation.service import ScenarioService, SimulationService

    browser, token, settings = web
    scenario = ScenarioService(settings.database_path)
    scenario.instantiate({"preview": scenario.preview()["preview"]})
    issue = "/projects/1/issues/1"
    form = token | dict(expected_version=1, developer=1, reviewer=2, tester=3,
                        development=120, review=40, qa=30, context=80)
    for invalid in [dict(developer=3), dict(reviewer=1), dict(tester=4), dict(context=69), dict(qa=0)]:
        response = await browser.post(issue + "/work", data=form | invalid, headers=HX)
        assert response.status_code == 422 and "Проверьте минуты" in response.text
    with connect(settings.database_path) as db:
        assert not db.execute("SELECT * FROM issue_stages").fetchall()
    assert (await browser.post(issue + "/work", data=form)).status_code == 303
    assert (await browser.post(issue + "/work", data=form, headers=HX)).status_code == 409
    assert (await browser.post(issue + "/move", data=token | dict(expected_version=2, target="todo"))).status_code == 303
    SimulationService(settings.database_path).advance(1, "2032-05-03", "day")
    page = await browser.get(issue)
    assert "150 мин · 4500,00 ₽" in page.text and "Code Review" in page.text
    board = await browser.get("/projects/1/board?assignee=team")
    assert "Исполнитель · Мир" in board.text
    backlog = await browser.get("/projects/1/backlog?assignee=unassigned")
    assert "Выбрать получателя уведомлений" not in backlog.text


@pytest.mark.parametrize("answer", ["accept", "decline"])
async def test_simulation_decision_http(web, answer):
    from app.modules.simulation.service import SimulationService

    browser, token, settings = web
    await browser.post("/scenarios/saas", data=token | await preview_saas(browser))
    assert "еженедельную сводку" not in (await browser.get("/projects")).text
    sim = SimulationService(settings.database_path)
    day = sim.advance(1, "2032-05-03", "start").to_day
    page = (await browser.get("/projects")).text
    url = re.search('action="(/simulation/events/[0-9]+/resolve)"', page)[1]
    assert "Добавить запрос" in page and "digest-story" not in page
    assert "Подготовить еженедельную" not in page
    data = dict(answer=answer, expected_day=day)
    assert (await browser.post(url, data=data)).status_code == 403
    data.update(token)
    assert (await browser.post(url, data=data | dict(answer="ack"))).status_code == 422
    assert (await browser.post(url, data=data | dict(expected_day="2032-05-03"))).status_code == 409
    response = await browser.post(url, data=data, headers=HX)
    assert response.status_code == 200 and "<html" not in response.text and url not in response.text
    assert (await browser.post(url, data=data)).status_code == 303
    other = "decline" if answer == "accept" else "accept"
    assert (await browser.post(url, data=data | dict(answer=other))).status_code == 409
    result = sim.advance(1, day, "effect")
    assert sim.advance(1, day, "effect") == result
    async with client(settings) as restarted:
        page = (await restarted.get("/projects")).text
        assert ("Подготовить еженедельную" in page) == (answer == "accept")
        assert ("Сводку отложили" in page) == (answer == "decline")
    with connect(settings.database_path) as db:
        assert db.execute("SELECT COUNT(*) FROM issues").fetchone()[0] == 3 + (answer == "accept")
        decision, = db.execute("SELECT id FROM domain_events WHERE event_type='simulation.resolved'").fetchall()
        assert db.execute("""SELECT json_extract(payload,'$.source_event') FROM domain_events
                             WHERE event_type='simulation.event' AND json_extract(payload,'$.type')='decision'
                          """).fetchall() == [decision]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


async def test_event_native_project_draft(web):
    from app.modules.simulation.service import SimulationService

    browser, token, settings = web
    await browser.post("/scenarios/saas", data=token | await preview_saas(browser))
    sim = SimulationService(settings.database_path)
    day = sim.advance(1, "2032-05-03", "start").to_day
    page = (await browser.get("/projects")).text
    url = re.search('action="(/simulation/events/[0-9]+/resolve)"', page)[1]
    draft = token | dict(name='Тест "А"', key="?", methodology="Hybrid", goal="<текст>")
    for answer, date, status in [("decline", "2032-05-03", 409), ("ack", day, 422), ("accept", day, 200)]:
        response = await browser.post(url, data=draft | dict(decision=f"{date}:{answer}"))
        assert response.status_code == status
        assert 'value="Тест &#34;А&#34;"' in response.text and 'value="?"' in response.text
        assert '<option selected>Hybrid</option>' in response.text and '&lt;текст&gt;' in response.text
    assert page.index('hidden form="project-draft" type="submit"') < page.index('name="decision"')
    for answer in ("accept", "decline"):
        assert f'form="project-draft" formaction="{url}" formnovalidate name="decision" value="{day}:{answer}"' in page
    assert sim.events()[0]["outcome"] == "accept"


async def test_project_events_and_date_share_snapshot(web, monkeypatch):
    from app.modules.projects import repository
    from app.modules.simulation.service import SimulationService

    browser, token, settings = web
    await browser.post("/scenarios/saas", data=token | await preview_saas(browser))
    with connect(settings.database_path) as db:
        db.execute("PRAGMA journal_mode=WAL")
    read_day = repository.virtual_date

    def advance_after_read(db):
        day = read_day(db)
        monkeypatch.setattr(repository, "virtual_date", read_day)
        SimulationService(settings.database_path).advance(1, day, "concurrent")
        return day

    monkeypatch.setattr(repository, "virtual_date", advance_after_read)
    page = (await browser.get("/projects")).text
    assert 'name="expected_day" value="2032-05-03"' in page
    assert "Добавить запрос" not in page
    refreshed = (await browser.get("/projects")).text
    assert 'name="expected_day" value="2032-05-04"' in refreshed and "Добавить запрос" in refreshed


async def test_home_counts_meetings_beyond_preview(web):
    from app.modules.company.service import CompanyService

    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    company = CompanyService(settings.database_path)
    for i, day in enumerate((4, 5, 6, 7, 10, 11)):
        company.schedule(1, f"2032-05-{day:02d}", 1, "meeting",
                         dict(expected_version=4 + i, minutes=30, start="09:00"))
    page = (await browser.get("/")).text
    assert "Ближайшие встречи<strong>6</strong>" in page
    assert page.count("в 09:00") == 5


async def test_home_empty_and_three_days(web):
    from app.modules.company.service import CompanyService
    from app.modules.projects.schemas import IssueMove, WorkPlan
    from app.modules.projects.service import IssueService

    browser, token, settings = web
    empty = await browser.get("/")
    assert empty.status_code == 200 and 'href="/scenarios/saas"' in empty.text
    assert "/simulation/advance" not in empty.text
    await browser.post("/scenarios/saas", data=token | await preview_saas(browser))
    path = settings.database_path
    day = "2032-05-03"
    CompanyService(path).schedule(1, day, 1, "meeting", dict(expected_version=5, minutes=60, start="09:00"))
    issues = IssueService(path)
    for n in (1, 2):
        issues.plan_work(1, n, WorkPlan(expected_version=1, developer=1, reviewer=2, tester=3,
                                        development=420, review=95, qa=104, context=100))
        issues.move(1, n, IssueMove(target="todo", expected_version=2))
    details = dict(expected_version=1, title="Проверить <план>", priority="High", description="", labels="",
                   start_date=day, due_date=day, acceptance_criteria="", parent_id="", predecessors="", assignee="user")
    assert (await browser.post("/projects/1/issues/3/details", data=token | details)).status_code == 303
    issues.move(1, 3, IssueMove(target="block", reason="Ждём доступ", expected_version=2))
    dependent = details | dict(expected_version=3, title="Проверить доставку", assignee="", predecessors="1",
                               start_date="", due_date="")
    assert (await browser.post("/projects/1/issues/2/details", data=token | dependent)).status_code == 303
    page = (await browser.get("/")).text
    assert "Ждём доступ" in page and "Проверить &lt;план&gt;" in page and "Сегодня" in page
    assert "Задачи со сроком<strong>1</strong>" in page and "Ближайшие встречи<strong>1</strong>" in page
    assert "09:00" in page and "1380 мин" in page and "Добавить запрос" not in page
    url = "/simulation/advance?home=1"
    assert (await browser.post(url, data=dict(expected_day=day, command_id="a"))).status_code == 403
    for i, following in enumerate(("2032-05-04", "2032-05-05", "2032-05-06")):
        data = token | dict(expected_day=day, command_id=f"home-{i}")
        response = await browser.post(url, data=data, headers=HX)
        assert response.status_code == 200 and "<html" not in response.text
        assert 'Рабочий день' in response.text and f'value="{following}"' in response.text
        assert "Ближайшие встречи<strong>0</strong>" in response.text and "09:00" not in response.text
        assert "<strong>Просрочено</strong>" in response.text
        retry = await browser.post(url, data=data)
        assert retry.status_code == 303 and retry.headers["location"] == "/"
        if not i:
            stale = await browser.post(url, data=data | dict(command_id="old"), headers=HX)
            assert stale.status_code == 409 and "Рабочий день" in stale.text
            decision = re.search('action="(/simulation/events/[0-9]+/resolve[?]home=1)"', response.text)[1]
            answer = await browser.post(decision, data=token | dict(expected_day=following, answer="accept"), headers=HX)
            assert "Принято" in answer.text and "Рабочий день" in answer.text
        day = following
    async with client(settings) as restarted:
        page = (await restarted.get("/")).text
        assert "2032-05-06" in page and "Ждём доступ" in page
        assert page.count("Подготовить еженедельную сводку") == 1 and 'href="/projects/1/issues/4"' in page
        assert "SAAS-1" in page and "Done" in page
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM simulation_day_runs").fetchone() == (3,)
        assert db.execute("SELECT issue_id, minutes, cost_kopecks FROM issue_work_logs ORDER BY day").fetchall() == [
            (1, 420, 1260000), (1, 100, 266667), (1, 100, 316667)]


async def test_inbox_dm_order_scope_read_and_restart(web):
    from app.modules.communication.service import ConversationService
    from app.modules.projects.service import NotFound

    browser, token, settings = web
    assert "Сообщений пока нет" in (await browser.get("/inbox")).text
    await calendar_setup(browser, token, settings)
    service = ConversationService(settings.database_path)
    url = "/inbox?project=1&employee=1"
    form = token | dict(body="  Привет <script>  ", command_id="a" * 32)
    assert (await browser.post("/inbox/send?project=1&employee=1", data={"body": "test"})).status_code == 403
    send = "/inbox/send?project=1&employee=1"
    for extra in (dict(body=" "), dict(body="x"*4001), dict(speaker="1"), dict(command_id="")):
        assert (await browser.post(send, data=form | extra, headers=HX)).status_code == 422
    assert (await browser.post(send, data=form)).headers["location"] == url
    retry = await browser.post(send, data=form, headers=HX)
    assert retry.text.count("[Офлайн · имитация]") == 1
    assert retry.headers["HX-Replace-Url"] == url and "&lt;script&gt;" in retry.text
    assert (await browser.post(send, data=form | dict(body="Другое"))).status_code == 409
    assert "Привет" not in (await browser.get("/inbox?project=2&employee=1")).text.split('id="thread"')[-1]
    assert (await browser.get("/inbox?project=1&employee=99")).status_code == 404
    with pytest.raises(NotFound):
        service.receive(1, 1, 2, "Ответ", "b"*32)
    service.receive(1, 1, 1, "Ответ один", "b"*32)
    page = await browser.get(url)
    assert page.text.index("Привет") < page.text.index("Ответ один", page.text.index('id="thread"'))
    service.receive(1, 1, 1, "Ответ два", "c"*32)
    read = "/inbox/read?project=1&employee=1"
    assert (await browser.post(read, data=token | dict(through="99"))).status_code == 422
    marked = await browser.post(read, data=token | dict(through="3", body="Мой черновик"), headers=HX)
    assert marked.status_code == 200 and "Мой черновик</textarea>" in marked.text
    async with client(settings) as restarted:
        unread = await restarted.get("/inbox?filter=unread")
        assert "Непрочитано · 1" in unread.text
        assert "Ответ два" in (await restarted.get(url)).text
    await browser.post(read, data=token | dict(through="4"))
    assert "Сообщений пока нет" in (await browser.get("/inbox?filter=unread")).text
    with connect(settings.database_path) as db:
        assert db.execute("SELECT seq FROM messages ORDER BY seq").fetchall() == [(1,), (2,), (3,), (4,)]
        assert db.execute("SELECT COUNT(*) FROM conversation_participants").fetchone() == (2,)
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


async def test_inbox_read_empty_reply_and_filter(web):
    from app.modules.communication.service import ConversationService

    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    ConversationService(settings.database_path).receive(1, 1, 1, "Ответ", "b"*32)
    query = "?project=1&employee=1&filter=unread"
    page = await browser.get("/inbox" + query)
    read_form = re.search(r'<form [^>]*hx-include="#reply"[^>]*>', page.text)[0]
    assert "novalidate" in read_form
    assert 'hx-post="/inbox/read?project=1&amp;employee=1&amp;filter=unread"' in read_form
    data = token | dict(through="1", body="")
    read = "/inbox/read" + query
    for invalid in (read.replace("unread", "unknown"), read + "&filter=all"):
        assert (await browser.post(invalid, data=data)).status_code == 404
    active = 'href="/inbox?filter=unread" aria-current="page"'
    error = await browser.post(read, data=data | dict(through="2"), headers=HX)
    assert error.status_code == 422 and active in error.text and "Непрочитано · 1" in error.text
    result = await browser.post(read, data=data, headers=HX)
    assert result.headers["HX-Replace-Url"] == "/inbox" + query
    assert active in result.text and "Сообщений пока нет" in result.text
    assert "Ответ" in result.text.split('id="thread"')[-1]


async def test_inbox_system_read_is_separate_from_decision(web):
    from app.modules.simulation.service import SimulationService

    browser, token, settings = web
    await browser.post("/scenarios/saas", data=token | await preview_saas(browser))
    sim = SimulationService(settings.database_path)
    sim.advance(1, "2032-05-03", "inbox")
    event = sim.home()["decisions"][0]["event_id"]
    assert "Владелец продукта" in (await browser.get("/inbox?filter=system")).text
    assert "Владелец продукта" in (await browser.get(f"/inbox?event={event}")).text
    assert "Владелец продукта" in (await browser.get("/inbox?filter=unread")).text
    query = f"?event={event}&filter=system"
    page = await browser.get("/inbox" + query)
    assert f'action="/inbox/read?event={event}&amp;filter=system"' in page.text
    result = await browser.post("/inbox/read" + query, data=token)
    assert result.status_code == 303 and result.headers["location"] == "/inbox" + query
    restored = await browser.get(result.headers["location"])
    assert 'href="/inbox?filter=system" aria-current="page"' in restored.text
    assert "Владелец продукта" not in (await browser.get("/inbox?filter=unread")).text
    assert sim.home()["decisions"][0]["event_id"] == event


async def test_inbox_upgrade_atomicity_and_membership(tmp_path):
    from app.db.migrate import MIGRATIONS
    from app.modules.communication.service import ConversationService
    from app.modules.projects.service import NotFound

    scripts = tmp_path / "previous"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:22]:
        (scripts / script.name).write_bytes(script.read_bytes())
    settings = Settings(tmp_path)
    path = settings.database_path
    migrate(path, scripts)
    async with client(settings) as browser:
        page = await browser.get("/projects")
        token = {"csrf": re.search('name="csrf" value="([^"]+)"', page.text)[1]}
        await calendar_setup(browser, token, settings)
        assert (await browser.get("/inbox")).status_code == 404
        before = set(tmp_path.glob("*.bak"))
        migrate(path)
        backups = set(tmp_path.glob("*.bak")) - before
        versions = {}
        for backup in backups:
            with connect(backup) as source:
                versions[source.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]] = backup
        assert sorted(versions) == [22, 23, 24, 25, 26, 27, 28, 29]
        with connect(versions[22]) as source, connect(tmp_path / "restore.db") as restored:
            source.backup(restored)
            assert restored.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (22,)
            assert restored.execute("SELECT COUNT(*) FROM project_members").fetchone() == (2,)
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        service = ConversationService(path)
        with connect(path) as db:
            db.execute("""CREATE TRIGGER reject_message BEFORE INSERT ON messages
                          BEGIN SELECT RAISE(ABORT,'rollback'); END""")
            with pytest.raises(sqlite3.IntegrityError):
                service.send(1, 1, "Тест", "0"*32)
            assert not db.execute("SELECT 1 FROM conversations").fetchall()
            assert not db.execute("SELECT 1 FROM domain_events WHERE event_type='message.sent'").fetchall()
            db.execute("DROP TRIGGER reject_message")
        await asyncio.gather(*(asyncio.to_thread(service.send, 1, 1, f"Текст {n}", f"{n:032x}")
                               for n in (1, 2, 1, 3)))
        assert [m["seq"] for m in service.inbox(1, 1)["messages"]] == [1, 2, 3]
        leave = token | dict(expected_version=4, employee_id=1)
        assert (await browser.post("/projects/1/team/leave", data=leave)).status_code == 303
        with pytest.raises(NotFound):
            service.send(1, 1, "Запрещено", "f"*32)
        assert not service.inbox(1, 1)["can_send"]
        assert len(service.inbox(1, 1)["messages"]) == 3
        service.receive(2, 1, 1, "Другая команда", "e"*32)
        assert len(service.inbox(2, 1)["messages"]) == 1
        with connect(path) as db:
            db.execute("INSERT INTO workspaces(id,name) VALUES (2,'OTHER')")
            db.execute("INSERT INTO projects(workspace_id,key,name,methodology) VALUES (2,'OTHER','Other','Scrum')")
            with pytest.raises(sqlite3.IntegrityError):
                db.execute("INSERT INTO conversations(workspace_id,project_id,dm_employee_id) VALUES(2,3,1)")
            with pytest.raises(NotFound):
                service.send(3, 1, "Чужой проект", "d"*32)


async def test_group_meeting(web):
    from app.modules.communication.meetings import MeetingService
    from app.modules.communication.service import ConversationService
    from app.modules.projects.service import NotFound

    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    await browser.post("/projects/1/team/create", data=token | PROFILE | dict(name="Аналитик", expected_version=4))
    form = token | dict(title="План", agenda="Обсудить <объём>", day="2032-05-03", start="10:00",
                        minutes=45, expected_version=5, member_1="on", member_2="on")
    create = "/meetings/new/1"
    assert (await browser.post(create, data={"title": "План"})).status_code == 403
    assert (await browser.post("/meetings/new/2", data=form)).status_code == 422
    for invalid in [dict(start="23:45"), dict(day="2032-02-31"), dict(member_3="on")]:
        assert (await browser.post(create, data=form | invalid)).status_code == 422
    assert (await browser.post(create, data=form | dict(minutes=0))).status_code == 422
    result = await browser.post(create, data=form)
    assert result.status_code == 303
    url = result.headers["location"]
    mid = int(url.split("/")[-1])
    assert f'href="{url}"' in (await browser.get("/")).text
    assert f'href="{url}"' in (await browser.get("/projects/1/calendar")).text
    assert (await browser.post(create, data=form)).status_code == 409
    assert (await browser.post(create, data=form | dict(expected_version=6, start="10:30"))).status_code == 422
    page = await browser.get(url)
    assert "Обсудить &lt;объём&gt;" in page.text and "Аналитик" in page.text
    message = token | dict(body="Вопрос", command_id="a"*32)
    for _ in range(2):
        sent = await browser.post(url+"/send", data=message, headers=HX)
        assert sent.status_code == 200
        assert f'id="minutes-{mid}-open" hx-preserve' in sent.text
        assert f'form="close-{mid}" name="expected_version" value="4"' in sent.text
    service = MeetingService(settings.database_path)
    with pytest.raises(NotFound):
        service.receive(mid, 99, "Ответ", "b"*32)
    service.receive(mid, 2, "Ответ", "b"*32)
    assert not ConversationService(settings.database_path).inbox()["entries"]
    close = token | dict(expected_version=4, minutes_text="Итоги", decisions="Согласовано")
    assert (await browser.post(url+"/close", data=close)).status_code == 409
    assert (await browser.post(url+"/close", data=close | dict(expected_version=5))).status_code == 303
    assert (await browser.post(url+"/send", data=message | dict(command_id="c"*32))).status_code == 409
    item = token | dict(expected_version=6, summary="Обновить план", owner=2, due="2032-05-05")
    for invalid in [dict(owner=3), dict(due="2032-05-02")]:
        assert (await browser.post(url+"/add", data=item | invalid)).status_code == 422
    assert (await browser.post(url+"/add", data=item)).status_code == 303
    review = token | dict(expected_version=7, item=1)
    assert (await browser.post(url+"/done", data=review)).status_code == 409
    assert (await browser.post(url+"/confirm", data=review)).status_code == 303
    assert (await browser.post(url+"/reject", data=review)).status_code == 409
    async with client(settings) as restarted:
        page = (await restarted.get(url)).text
        assert page.index("Вопрос") < page.index("Ответ") and "Итоги" in page and "Согласовано" in page
        assert "Обновить план" in page and "В работе" in page
    with connect(settings.database_path) as db:
        assert db.execute("SELECT employee_id,minutes FROM capacity_entries ORDER BY employee_id").fetchall() == [(1, 45), (2, 45)]
        assert db.execute("SELECT seq,speaker FROM messages ORDER BY seq").fetchall() == [(1, 0), (2, 1), (3, 2), (4, 2)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


async def test_meeting_minutes_draft_survives_send(web, tmp_path):
    from fastapi.responses import HTMLResponse

    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    created = await browser.post("/meetings/new/1", data=token | dict(
        title="План", agenda="Объём", day="2032-05-03", start="10:00",
        minutes=30, expected_version=4, member_1="on"))
    url = created.headers["location"]
    app = create_app(settings)

    @app.get("/draft-test")
    async def draft_test():
        return HTMLResponse(f'<iframe width="1200" src="{url}"></iframe>' + """
        <script>
        window.onload = () => {
          const doc = document.querySelector("iframe").contentDocument;
          const field = name => doc.querySelector('[name="' + name + '"]');
          field("minutes_text").closest("details").open = true;
          field("minutes_text").value = "Итоги";
          field("decisions").value = "Решение";
          const messages = ["   ", "Вопрос", "Уточнение"];
          function send() {
            const message = messages.shift();
            field("body").value = message;
            doc.addEventListener("htmx:afterSettle", () => {
              const minutes = field("minutes_text");
              if (!minutes.closest("details").open || minutes.value !== "Итоги" ||
                  field("decisions").value !== "Решение") return;
              if (message.trim() ? field("body").value || !doc.body.textContent.includes(message)
                                 : !doc.querySelector("[role=alert]")) return;
              if (messages.length === 1) {
                doc.querySelector("[data-theme-toggle]").click();
                document.querySelector("iframe").width = 375;
              }
              if (messages.length) return send();
              doc.addEventListener("htmx:afterSettle", () => {
                if (doc.querySelector('form[action$="/edit"]')) document.title = "draft-saved";
              }, {once: true});
              minutes.form.requestSubmit();
            }, {once: true});
            field("body").form.requestSubmit();
          }
          send();
        };
        </script>""")

    check_draft_in_chrome(app, tmp_path)
    page = await browser.get(url)
    assert "Итоги" in page.text and "Решение" in page.text


async def test_meeting_speaker_selection_and_context(web):
    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    for i, role in enumerate(["BE", "BA", "UX"], 2):
        data = PROFILE | dict(name=f"Участник {i}", persona=f"Личный профиль {i}",
                              role=role, expected_version=i+2)
        await browser.post("/projects/1/team/create", data=token | data)
    form = token | dict(title="План", agenda="Проверка", day="2032-05-03", start="10:00",
                        minutes=45, expected_version=7, member_1="on", member_2="on",
                        member_3="on", member_4="on")
    url = (await browser.post("/meetings/new/1", data=form)).headers["location"]
    message = token | dict(body="Что с API?", command_id="a"*32, recipient="2")
    for value in ("99", "0", "-1", "1.5"):
        assert (await browser.post(url+"/send", data=message | dict(recipient=value))).status_code == 422
    for _ in range(2):
        sent = await browser.post(url+"/send", data=message, headers=HX)
        assert sent.status_code == 200 and 'name="recipient"' in sent.text
    assert (await browser.post(url+"/send", data=message | dict(recipient="1"))).status_code == 409
    with connect(settings.database_path) as db:
        assert db.execute("SELECT speaker FROM messages ORDER BY seq").fetchall() == [(0,), (2,)]
        snapshot, = db.execute("SELECT request_json FROM llm_requests").fetchone()
        assert "Личный профиль 2" in snapshot and "Личный профиль 3" not in snapshot
        assert "Проверка" in snapshot and "Что с API?" in snapshot
    auto = message | dict(body="Участник 4, обсудим дизайн", command_id="b"*32, recipient="")
    assert (await browser.post(url+"/send", data=auto)).status_code == 303
    with connect(settings.database_path) as db:
        speakers = [r[0] for r in db.execute("SELECT speaker FROM messages ORDER BY seq")]
        assert speakers[:4] == [0, 2, 0, 4] and len(speakers) == 6 and len(set(speakers[3:])) == 3
        last = json.loads(db.execute("SELECT request_json FROM llm_requests ORDER BY rowid DESC").fetchone()[0])
        assert sum("Офлайн" in msg for msg in last["transcript_tail"]) == 3
        assert db.execute("SELECT COUNT(*) FROM capacity_entries").fetchone() == (4,)


async def test_dm_failure_retry_after_restart(web, monkeypatch):
    from app.integrations.llm.provider import FakeProvider

    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    query = "?project=1&employee=1"

    def timeout(self, request):
        raise TimeoutError("private")

    with monkeypatch.context() as patch:
        patch.setattr(FakeProvider, "generate", timeout)
        form = token | dict(body="Мой вопрос", command_id="b"*32)
        sent = await browser.post("/inbox/send"+query, data=form, headers=HX)
        assert sent.status_code == 200 and "не удалось получить ответ" in sent.text
        assert "private" not in sent.text and "Мой вопрос" in sent.text
    async with client(settings) as restarted:
        page = (await restarted.get("/inbox"+query)).text
        data = {field: re.search(f'name="{field}" value="([^"]+)"', page)[1]
                for field in ("csrf", "request_id", "attempt")}
        retry = "/inbox/retry"+query
        assert (await restarted.post("/meetings/1/retry", data=data)).status_code == 404
        denied = await restarted.post(retry, data=data | dict(request_id="f"*32))
        assert denied.status_code == 409
        result = await restarted.post(retry, data=data, headers=HX)
        assert result.status_code == 200 and result.text.count("[Офлайн · имитация]") == 1
        assert (await restarted.post(retry, data=data)).status_code == 409
    with connect(settings.database_path) as db:
        assert db.execute("SELECT attempt,status FROM llm_requests").fetchall() == [(2, "succeeded")]
        assert db.execute("SELECT speaker FROM messages ORDER BY seq").fetchall() == [(0,), (1,)]


def check_draft_in_chrome(app, tmp_path):
    import shutil
    import socket
    import subprocess
    import threading
    from pathlib import Path

    import uvicorn

    chrome = (shutil.which("chromium") or shutil.which("google-chrome")
              or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if not Path(chrome).is_file():
        pytest.skip("Chrome or Chromium required for HTMX regression")

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            result = subprocess.run([
                chrome, "--headless", "--no-first-run", "--disable-background-networking",
                f"--user-data-dir={tmp_path / 'chrome'}", "--virtual-time-budget=5000", "--dump-dom",
                f"http://127.0.0.1:{sock.getsockname()[1]}/draft-test",
            ], capture_output=True, text=True, timeout=30, check=True)
            assert "<title>draft-saved</title>" in result.stdout
        finally:
            server.should_exit = True
            thread.join(timeout=5)

@pytest.mark.parametrize("meeting", [False, True])
async def test_retry_keeps_composer(web, tmp_path, monkeypatch, meeting):
    from fastapi.responses import HTMLResponse
    from app.integrations.llm.provider import FakeProvider

    browser, token, settings = web
    await calendar_setup(browser, token, settings)
    url = "/inbox?project=1&employee=1"
    send = "/inbox/send?project=1&employee=1"
    if meeting:
        created = await browser.post("/meetings/new/1", data=token | dict(
            title="План", agenda="Объём", day="2032-05-03", start="10:00",
            minutes=30, expected_version=4, member_1="on"))
        url = created.headers["location"]
        send = url + "/send"

    def timeout(self, request):
        raise TimeoutError

    with monkeypatch.context() as patch:
        patch.setattr(FakeProvider, "generate", timeout)
        sent = await browser.post(send, data=token | dict(body="Вопрос", command_id="d"*32), headers=HX)
        assert "не удалось получить ответ" in sent.text
    app = create_app(settings)

    @app.get("/draft-test")
    async def draft_test():
        return HTMLResponse(f'<iframe width="1200" src="{url}"></iframe>' + """
        <script>
        window.onload = () => {
          const doc = document.querySelector("iframe").contentDocument;
          const field = name => doc.querySelector('[name="' + name + '"]');
          if (field("recipient")) field("recipient").value = "1";
          field("body").value = "Черновик";
          doc.addEventListener("htmx:afterSettle", () => {
            if (field("body").value !== "Черновик" || field("request_id") ||
                (field("recipient") && field("recipient").value !== "1")) return;
            doc.querySelector("[data-theme-toggle]").click();
            document.querySelector("iframe").width = 375;
            doc.addEventListener("htmx:afterSettle", () => {
              if (!field("body").value && doc.body.textContent.includes("Черновик"))
                document.title = "draft-saved";
            }, {once: true});
            field("body").form.requestSubmit();
          }, {once: true});
          field("request_id").form.requestSubmit();
        };
        </script>""")

    check_draft_in_chrome(app, tmp_path)
    with connect(settings.database_path) as db:
        assert db.execute("SELECT speaker FROM messages ORDER BY seq").fetchall() == [(0,), (1,), (0,), (1,)]
