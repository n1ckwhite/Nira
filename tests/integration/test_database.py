import shutil
import sqlite3

import pytest

from app.db.connection import connect
from app.db.migrate import MIGRATIONS, MigrationError, migrate
from app.db.uow import unit_of_work


@pytest.fixture
def baseline(tmp_path):
    directory = tmp_path / "baseline"
    directory.mkdir()
    shutil.copy(MIGRATIONS / "001_foundation.sql", directory)
    return directory


@pytest.fixture
def db(tmp_path, baseline):
    path = tmp_path / "data" / "test.sqlite3"
    migrate(path, baseline)
    return path


def test_restart_preserves_seed_and_data(db, baseline):
    with unit_of_work(db) as conn:
        conn.execute("INSERT INTO workspaces(name) VALUES (?)", ("Test",))
    migrate(db, baseline)
    with connect(db) as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("SELECT name FROM workspaces").fetchone()[0] == "Test"
        assert conn.execute("SELECT version FROM schema_migrations").fetchall() == [(1,)]
        assert conn.execute(
            "SELECT name FROM workflow_states ORDER BY position"
        ).fetchall() == [(name,) for name in (
            "Backlog", "To Do", "In Progress", "Code Review", "QA", "Done", "Cancelled"
        )]
        assert conn.execute(
            "SELECT to_state_id FROM workflow_transitions WHERE from_state_id = 6"
        ).fetchall() == [(3,)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert not list(db.parent.glob("*.bak"))


def test_foreign_key_failure_rolls_back_whole_unit(db):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with unit_of_work(db) as conn:
            conn.execute("INSERT INTO workspaces(name) VALUES ('rollback')")
            conn.execute("INSERT INTO workflows(project_id, name) VALUES (99, 'bad')")
    with connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM workspaces").fetchone() == (0,)


def test_upgrade_backup_restore_and_newer_database(db, tmp_path, baseline):
    scripts = shutil.copytree(baseline, tmp_path / "scripts")
    with unit_of_work(db) as conn:
        conn.execute("INSERT INTO workspaces(name) VALUES ('before')")
    (scripts / "002_upgrade.sql").write_text("UPDATE workspaces SET name='after';")
    migrate(db, scripts)
    with connect(db) as conn:
        assert conn.execute("SELECT name FROM workspaces").fetchone() == ("after",)
    with pytest.raises(MigrationError, match="newer"):
        migrate(db, baseline)
    backup, = db.parent.glob("*.bak")
    with connect(backup) as source, connect(tmp_path / "restored.db") as restored:
        source.backup(restored)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert restored.execute("PRAGMA foreign_key_check").fetchall() == []
        assert restored.execute("SELECT name FROM workspaces").fetchone() == ("before",)
        assert restored.execute("SELECT version FROM schema_migrations").fetchall() == [(1,)]


def test_checksum_mismatch_rejected(db, tmp_path, baseline):
    scripts = shutil.copytree(baseline, tmp_path / "scripts")
    script = next(scripts.glob("001_*.sql"))
    script.write_bytes(script.read_bytes() + b"\n")
    with pytest.raises(MigrationError, match="checksum"):
        migrate(db, scripts)


def test_failed_upgrade_rolls_back_schema_and_data(db, tmp_path, baseline):
    scripts = shutil.copytree(baseline, tmp_path / "scripts")
    (scripts / "002_invalid.sql").write_text(
        "CREATE TABLE partial(id INTEGER); INSERT INTO partial VALUES (1);"
        "INSERT INTO missing VALUES (2);"
    )
    with pytest.raises(sqlite3.OperationalError, match="missing"):
        migrate(db, scripts)
    with connect(db) as conn:
        assert conn.execute("SELECT version FROM schema_migrations").fetchall() == [(1,)]
        assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='partial'").fetchall()


def test_issue_scope_and_atomic_history(db):
    with unit_of_work(db) as conn:
        conn.execute("INSERT INTO workspaces(id, name) VALUES (1, 'Test')")
        for project in (1, 2):
            conn.execute(
                "INSERT INTO projects(id, workspace_id, key, name, methodology) "
                "VALUES (?, 1, ?, 'Test', 'Scrum')", (project, f"T{project}")
            )
            conn.execute(
                "INSERT INTO workflows(id, project_id, name) VALUES (?, ?, 'Test')",
                (project + 1, project),
            )
            conn.execute(
                "INSERT INTO workflow_states(id, workflow_id, code, name, category, position) "
                "VALUES (?, ?, 'todo', 'To Do', 'pending', 0)", (project + 7, project + 1)
            )

    insert = (
        "INSERT INTO issues(id, project_id, number, workflow_id, state_id, title, type, priority, rank) "
        "VALUES (?, 1, 1, ?, ?, 'Test', 'Task', 'Normal', 1)"
    )
    for workflow, state in [(1, 1), (2, 9), (3, 9)]:
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            with unit_of_work(db) as conn:
                conn.execute(insert, (1, workflow, state))

    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        with unit_of_work(db) as conn:
            conn.execute(insert, (1, 2, 8))
            conn.execute(
                "INSERT INTO domain_events(workspace_id, project_id, issue_id, actor, "
                "event_type, payload, virtual_date) VALUES "
                "(1, 1, 1, 'system', 'issue.created', '{}', '2026-01-01')"
            )
            conn.execute(insert, (2, 2, 8))
    with connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM issues").fetchone() == (0,)
        assert conn.execute("SELECT count(*) FROM domain_events").fetchone() == (0,)


def test_script_cannot_commit_partial_changes(db, tmp_path, baseline):
    scripts = shutil.copytree(baseline, tmp_path / "scripts")
    (scripts / "002_transaction.sql").write_text(
        "INSERT INTO workspaces(name) VALUES ('partial'); COMMIT;"
    )
    with pytest.raises(sqlite3.DatabaseError):
        migrate(db, scripts)
    with connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM workspaces").fetchone() == (0,)


def test_blocker_upgrade_preserves_existing_issue(db):
    from app.modules.projects.schemas import IssueCreate, ProjectCreate
    from app.modules.projects.service import IssueService, ProjectService

    project = ProjectService(db).create(ProjectCreate(key="PM", name="Проект", methodology="Scrum"))
    IssueService(db).create(project.id, IssueCreate(title="Тест", type="Task", priority="Low"))
    migrate(db)
    migrate(db)
    issue = ProjectService(db).detail(project.id, 1)["issues"][0]
    assert (issue["title"], issue["version"], issue["reason"]) == ("Тест", 1, None)
    with connect(db) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_history_upgrade_with_interleaved_issues(db, baseline):
    from app.modules.projects.schemas import IssueCreate, IssueMove, ProjectCreate
    from app.modules.projects.service import IssueService, ProjectService

    shutil.copy(MIGRATIONS / "002_issue_blockers.sql", baseline)
    migrate(db, baseline)
    project = ProjectService(db).create(ProjectCreate(key="PM", name="Проект", methodology="Scrum"))
    service = IssueService(db)
    data = IssueCreate(title="Тест", type="Task", priority="Low")
    service.create(project.id, data)
    service.move(project.id, 1, IssueMove(target="block", expected_version=1, reason="wait"))
    service.create(project.id, data)
    service.move(project.id, 1, IssueMove(target="unblock", expected_version=2))
    migrate(db)
    migrate(db)
    move = service.move(project.id, 1, IssueMove(target="todo", expected_version=3))
    with connect(db) as conn:
        assert conn.execute("""SELECT issue_id, sequence, old_reason, new_reason
                               FROM issue_change_history ORDER BY event_id""").fetchall() == [
            (1, 1, None, None), (1, 2, None, "wait"), (2, 1, None, None),
            (1, 3, "wait", None), (1, 4, None, None)]
        assert conn.execute("SELECT new_status FROM issue_status_history WHERE event_id=?",
                            (move.event_id,)).fetchone() == ("todo",)
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_backlog_upgrade_preserves_order_and_rejects_foreign_epic(db, baseline):
    from app.modules.projects.schemas import IssueCreate, ProjectCreate
    from app.modules.projects.service import IssueService, ProjectService

    for name in ("002_issue_blockers.sql", "003_issue_history.sql"):
        shutil.copy(MIGRATIONS / name, baseline)
    migrate(db, baseline)
    for key in ("PM", "ALT"):
        project = ProjectService(db).create(ProjectCreate(key=key, name=key, methodology="Scrum"))
        for kind in ("Epic", "Story"):
            IssueService(db).create(project.id, IssueCreate(title=kind, type=kind, priority="Low"))
    migrate(db)
    migrate(db)
    with connect(db) as conn:
        assert conn.execute("""SELECT rank, sp, planned_minutes, epic_id FROM issues
                               WHERE project_id=1 ORDER BY number""").fetchall() == [
            (1, None, None, None), (2, None, None, None)]
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE issues SET epic_id=3 WHERE id=2")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE issues SET rank=1 WHERE id=2")
        conn.execute("UPDATE issues SET epic_id=1 WHERE id=2")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("UPDATE issues SET type='Story' WHERE id=1")
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
