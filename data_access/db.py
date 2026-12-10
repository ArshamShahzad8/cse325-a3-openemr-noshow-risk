"""SQLite connection helpers for the simulated OpenEMR database."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def open_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open a connection with row access by column name and foreign keys on."""
    if str(db_path) != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(db_path) != ":memory:":
        # WAL: readers (the risk service) are not blocked while the scheduler commits,
        # and commits are cheaper. Without it, lock contention under 20 concurrent
        # bookings pushed AI round trips to ~294 ms, next to the 300 ms timeout (D10).
        # synchronous=NORMAL in WAL is crash-safe; only the last commits can be lost on
        # power failure, never corrupted.
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    return conn


@contextmanager
def connect(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success, rolls back on error, and always closes."""
    conn = open_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(conn: sqlite3.Connection) -> None:
    """Create all tables (idempotent) and seed default policy settings."""
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()
