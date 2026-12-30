import sqlite3

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.db.connection import connect
from app.db.migrate import migrate
from app.main import create_app
from app.modules.company.service import CompanyService
from app.modules.management.risks import InvalidOwner, RiskService
from app.modules.projects.schemas import ProjectCreate
from app.modules.projects.service import NotFound, ProjectService, StaleVersion

DATA = dict(title="Задержка поставки", probability=5, impact=1, owner_id=1,
            trigger="Нет ответа", strategy="mitigate", mitigation="Резерв", contingency="Замена")


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "nira.sqlite3"
    migrate(path)
    for key in ("ONE", "TWO"):
        ProjectService(path).create(ProjectCreate(key=key, name=key, methodology="Kanban"))
    company = CompanyService(path)
    company.apply(1, "company", dict(expected_version=1, name="Тест"))
    company.apply(1, "create", dict(expected_version=2, name="Участник", role="QA",
                                    seniority="Junior", rate="0", productivity=100, morale=100, fatigue=100))
    return path


def test_risk_validation_and_scope(path):
    service = RiskService(path)
    for field, value in [("probability", 0), ("impact", 6), ("impact", True), ("probability", "1.5"),
                         ("trigger", " "), ("strategy", "other"), ("mitigation", ""), ("contingency", ""),
                         ("owner_id", 0), ("score", 10)]:
        with pytest.raises(ValidationError):
            service.register_risk(1, DATA | {field: value})
    with pytest.raises(InvalidOwner):
        service.register_risk(2, DATA)
    assert not service.page(1)["risks"]
    rid = service.register_risk(1, DATA)
    with pytest.raises(NotFound):
        service.realise_risk(2, rid, {"expected_version": 1})
    CompanyService(path).apply(1, "leave", dict(employee_id=1, expected_version=3))
    with pytest.raises(InvalidOwner):
        service.register_risk(1, DATA)
    assert service.page(1, rid)["current"]["owner"] == "Участник"


def test_atomic_realisation_and_restart(path):
    service = RiskService(path)
    rid = service.register_risk(1, DATA)
    with connect(path) as db, db:
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON risk_history
                      BEGIN SELECT RAISE(ABORT, 'rollback'); END""")
        before = db.execute("SELECT COUNT(*) FROM domain_events").fetchone()
    with pytest.raises(sqlite3.IntegrityError):
        service.realise_risk(1, rid, {"expected_version": 1})
    with connect(path) as db, db:
        assert db.execute("SELECT COUNT(*) FROM domain_events").fetchone() == before
        assert not db.execute("SELECT * FROM issues").fetchall()
        db.execute("DROP TRIGGER fail")
    service.realise_risk(1, rid, {"expected_version": 1})
    for version in (1, 2):
        with pytest.raises(StaleVersion):
            service.realise_risk(1, rid, {"expected_version": version})
    migrate(path)
    page = RiskService(path).page(1, rid)
    assert page["current"]["number"] == 1 and page["current"]["status"] == "realised"
    assert [h["status"] for h in page["history"]] == ["open", "realised"]
    with connect(path) as db:
        assert db.execute("SELECT project_id,title FROM issues").fetchall() == [(1, DATA["title"])]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_register_matrix_and_drawer(path):
    app = create_app(Settings(path.parent))
    url = "/projects/1/risks"
    csrf = {"csrf": app.state.csrf}
    hx = {"HX-Request": "true"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1") as c:
        assert "Нет зарегистрированных рисков" in (await c.get(url)).text
        assert (await c.post(url, data=DATA)).status_code == 403
        bad = await c.post(url, data=DATA | csrf | {"impact": "6"}, headers=hx)
        assert bad.status_code == 422 and 'role="alert"' in bad.text and DATA["title"] in bad.text
        assert (await c.post(url, data=DATA | csrf)).status_code == 303
        assert (await c.post(url, data=DATA | csrf | {"title": "Сбой", "impact": 5})).status_code == 303
        matrix = await c.get(url + "?view=matrix&owner=1&status=open")
        assert matrix.text.count('data-cell=') == 25
        assert 'data-cell="5-1">1</a>' in matrix.text
        filtered = await c.get(url + "?probability=5&impact=1")
        assert DATA["title"] in filtered.text and "Сбой" not in filtered.text
        assert "Сбой" in (await c.get(url + "?score=25")).text
        assert (await c.get(url + "?score=26")).status_code == 422
        drawer = await c.get(url + "?risk=1", headers=hx)
        assert "<dialog" in drawer.text and "Замена" in drawer.text
        post = url + "/1/realise"
        data = csrf | {"expected_version": 1}
        result = await c.post(post, data=data, headers=hx)
        assert result.status_code == 200 and '/projects/1/issues/1' in result.text
        assert (await c.post(post, data=data, headers=hx)).status_code == 409
        assert (await c.post(url + "/2/close", data=data)).status_code == 303
        assert (await c.post(url + "/2/realise", data=csrf | {"expected_version": 2})).status_code == 409


def test_revision_keeps_prior_snapshot(path):
    service = RiskService(path)
    rid = service.register_risk(1, DATA)
    edit = DATA | dict(expected_version=1, probability=1, impact=2, strategy="transfer", trigger="Задержка")
    service.register_risk(1, edit, rid)
    with pytest.raises(StaleVersion):
        service.register_risk(1, edit, rid)
    page = service.page(1, rid)
    assert page["current"]["score"] == 2
    assert [h["snapshot"]["trigger"] for h in page["history"]] == ["Нет ответа", "Задержка"]
    with connect(path) as db:
        for sql in ("UPDATE risks SET impact=1.5", "UPDATE risks SET probability=6",
                    "UPDATE risks SET status='realised'"):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(sql)


def test_upgrade_with_project_and_restore(tmp_path):
    from app.db.migrate import MIGRATIONS

    scripts = tmp_path / "previous"
    scripts.mkdir()
    for script in sorted(MIGRATIONS.glob("*.sql"))[:26]:
        (scripts / script.name).write_bytes(script.read_bytes())
    db = tmp_path / "old.db"
    migrate(db, scripts)
    ProjectService(db).create(ProjectCreate(key="OLD", name="Проект", methodology="Scrum"))
    previous = set(tmp_path.glob("*.bak"))
    script = MIGRATIONS / "027_risks.sql"
    (scripts / script.name).write_bytes(script.read_bytes())
    migrate(db, scripts)
    backup, = set(tmp_path.glob("*.bak")) - previous
    assert RiskService(db).page(1)["project"]["key"] == "OLD"
    with connect(backup) as source, connect(tmp_path / "restored.db") as restored:
        source.backup(restored)
        assert restored.execute("SELECT MAX(version) FROM schema_migrations").fetchone() == (26,)
        assert restored.execute("SELECT key FROM projects").fetchone() == ("OLD",)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)


@pytest.mark.anyio
async def test_invalid_stale_edit_keeps_draft_version_and_filters(path):
    service = RiskService(path)
    rid = service.register_risk(1, DATA)
    service.register_risk(1, DATA | dict(expected_version=1, title="Новая версия"), rid)
    service.register_risk(1, DATA | dict(title="Другой балл", impact=4))
    app = create_app(Settings(path.parent))
    base = "http://127.0.0.1/projects/1/risks"
    edit = f"{base}/{rid}/edit"
    draft = DATA | dict(expected_version=1, csrf=app.state.csrf, trigger=" ")
    hx = {"HX-Request": "true", "HX-Current-URL": base + "?score=5&status=open"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
        for headers in ({}, hx):
            invalid = await client.post(edit, data=draft, headers=headers)
            assert invalid.status_code == 422
            form = invalid.text.split(f'action="/projects/1/risks/{rid}/edit"')[1].split("</form>")[0]
            assert DATA["title"] in form
            assert 'name="expected_version" value="1"' in form
        assert "Другой балл" not in invalid.text
        assert '<option selected>5</option>' in invalid.text
        conflict = await client.post(edit, data=draft | {"trigger": "Исправлено"}, headers=hx)
        assert conflict.status_code == 409
        assert "Новая версия" in conflict.text and "Другой балл" not in conflict.text
        hx["HX-Current-URL"] = base + "?view=matrix&owner=1&score=5"
        matrix = await client.post(edit, data=draft, headers=hx)
        assert matrix.status_code == 422
        assert 'data-cell="5-1">1</a>' in matrix.text and 'data-cell="5-4">0</a>' in matrix.text
