import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.db.connection import connect


@contextmanager
def unit_of_work(path: Path) -> Iterator[sqlite3.Connection]:
    """Own a short write transaction, including any associated history."""
    with connect(path) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
