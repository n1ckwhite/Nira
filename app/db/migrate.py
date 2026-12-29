import hashlib
import re
import sqlite3
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.config import Settings
from app.db.connection import connect
from app.db.uow import unit_of_work

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


class MigrationError(RuntimeError):
    pass


def _scripts(directory: Path) -> list[tuple[str, str]]:
    scripts = []
    for version, path in enumerate(sorted(directory.glob("*.sql")), start=1):
        if not re.fullmatch(rf"{version:03d}_[a-z0-9_]+\.sql", path.name):
            raise MigrationError(f"Expected migration {version:03d}, found {path.name}")
        raw = path.read_bytes()
        scripts.append((hashlib.sha256(raw).hexdigest(), raw.decode("utf-8")))
    if not scripts:
        raise MigrationError("No migrations found")
    return scripts


def _backup(path: Path) -> None:
    # A separate reader sees the last commit while BEGIN IMMEDIATE excludes writers.
    with NamedTemporaryFile(
        dir=path.parent, prefix=path.name + ".", suffix=".bak", delete=False
    ) as file:
        target = Path(file.name)
    try:
        with connect(path) as source, connect(target) as copy:
            source.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise MigrationError("Backup integrity check failed")
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def _authorize_statement(action: int, *_: object) -> int:
    if action in (sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _execute(conn: sqlite3.Connection, sql: str) -> None:
    # executescript may implicitly commit the enclosing transaction.
    start = 0
    for end, char in enumerate(sql, start=1):
        if char == ";" and sqlite3.complete_statement(sql[start:end]):
            conn.execute(sql[start:end])
            start = end
    if sql[start:].strip():
        conn.execute(sql[start:])


def migrate(path: Path, directory: Path = MIGRATIONS) -> None:
    scripts = _scripts(directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    while True:
        with unit_of_work(path) as conn:
            tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            if tables and "schema_migrations" not in tables:
                raise MigrationError("Unmanaged database")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    checksum TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                )
            """)
            applied = conn.execute(
                "SELECT version, checksum FROM schema_migrations ORDER BY version"
            ).fetchall()
            if applied and applied[-1][0] > len(scripts):
                raise MigrationError("Database is newer than application")
            for index, (number, digest) in enumerate(applied, start=1):
                if number != index or digest != scripts[index - 1][0]:
                    raise MigrationError(f"Migration history or checksum mismatch: {number}")
            if len(applied) == len(scripts):
                return
            version = len(applied) + 1
            checksum, sql = scripts[version - 1]
            if tables:
                _backup(path)
            # Only the UoW may end the transaction, even if a script contains COMMIT.
            conn.set_authorizer(_authorize_statement)
            try:
                _execute(conn, sql)
            finally:
                # Python 3.10 does not support set_authorizer(None).
                conn.set_authorizer(lambda *_: sqlite3.SQLITE_OK)
            if conn.execute("PRAGMA foreign_key_check").fetchone():
                raise MigrationError("Migration broke foreign keys")
            conn.execute(
                "INSERT INTO schema_migrations(version, checksum, applied_at) "
                "VALUES (?, ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                (version, checksum),
            )
            if version == len(scripts):
                return


if __name__ == "__main__":
    migrate(Settings.from_env().database_path)
