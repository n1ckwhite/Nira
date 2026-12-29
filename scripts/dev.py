"""Portable development commands for the local NIRA checkout."""

import argparse
import os
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / ".venv/bin/python"
SMOKE = "tests/integration/test_projects.py::test_create_restart_and_scope"


def run(*args, env=None):
    subprocess.run([PYTHON, *args], cwd=ROOT, env=env, check=True)


def backup(source: Path, target: Path):
    if not source.is_file() or source.stat().st_size == 0:
        raise ValueError("Expected an existing nonempty SQLite database")
    uri = source.resolve().as_uri() + "?mode=ro"
    # Publish only a verified copy. Hard linking fails if the destination exists.
    with tempfile.NamedTemporaryFile(dir=target.parent) as temp:
        with closing(sqlite3.connect(uri, uri=True)) as db, closing(sqlite3.connect(temp.name)) as copy:
            db.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Backup integrity check failed")
        os.link(temp.name, target)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("setup", "run", "migrate", "test", "lint", "smoke", "check"):
        commands.add_parser(name)
    snapshot = commands.add_parser("backup")
    snapshot.add_argument("--db", type=Path, required=True)
    snapshot.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "setup":
        if not PYTHON.exists():
            subprocess.run([sys.executable, "-m", "venv", ROOT / ".venv"], check=True)
        run("-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", "requirements.txt")
        run("-m", "pip", "check")
    elif args.command == "backup":
        backup(args.db, args.output)
    elif not PYTHON.exists():
        parser.error("Run python3 scripts/dev.py setup first")
    elif args.command == "run":
        os.chdir(ROOT)
        os.execv(PYTHON, [str(PYTHON), "-m", "uvicorn", "app.main:app",
                          "--host", "127.0.0.1", "--port", "8000"])
    elif args.command == "migrate":
        run("-m", "app.db.migrate")
    else:
        if args.command in ("lint", "check"):
            run("-m", "compileall", "-q", "-f", "app", "scripts", "tests")
        for name, selection in (("test", []), ("smoke", [SMOKE])):
            if args.command in (name, "check"):
                with tempfile.TemporaryDirectory() as data:
                    env = dict(os.environ, NIRA_DATA_DIR=data, OPENROUTER_API_KEY="")
                    run("-m", "pytest", "-q", *selection, env=env)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (OSError, sqlite3.Error, ValueError) as error:
        sys.exit(str(error))
