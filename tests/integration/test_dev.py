import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

from app.db.migrate import migrate

DEV = Path(__file__).resolve().parents[2] / "scripts/dev.py"


def backup(source, target):
    return subprocess.run(
        [sys.executable, DEV, "backup", "--db", source, "--output", target],
        check=False,
    ).returncode


def test_backup_restores_and_never_overwrites(tmp_path):
    source = tmp_path / "source database.sqlite3"
    target = tmp_path / "snapshot.bak"
    migrate(source)
    assert backup(source, target) == 0
    restored = tmp_path / "restored.sqlite3"
    with closing(sqlite3.connect(target)) as snapshot, closing(sqlite3.connect(restored)) as db:
        snapshot.backup(db)
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("SELECT COUNT(*) FROM workflow_transitions").fetchone() == (14,)
    original = target.read_bytes()
    assert backup(source, target) != 0
    assert target.read_bytes() == original
    assert backup(source, source) != 0


def test_backup_missing_or_invalid_source(tmp_path):
    source = tmp_path / "missing.sqlite3"
    target = tmp_path / "snapshot.bak"
    assert backup(source, target) != 0
    assert not source.exists() and not target.exists()
    source.write_bytes(b"invalid" * 100)
    assert backup(source, target) != 0
    assert not target.exists()
