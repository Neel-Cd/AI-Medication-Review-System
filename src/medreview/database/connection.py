"""Opens the SQLite database and creates the tables when needed."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Union

from medreview.config import DB_PATH

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
SCHEMA_VERSION = 1


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables if they do not exist yet."""
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


def get_connection(db_path: Optional[Union[str, Path]] = None) -> sqlite3.Connection:
    """Return a ready connection. Creates the folder, file and tables if missing.

    Pass ":memory:" for a temporary database (used in tests).
    """
    path = db_path if db_path is not None else DB_PATH
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    init_db(conn)
    return conn


@contextmanager
def connect(db_path: Optional[Union[str, Path]] = None) -> Iterator[sqlite3.Connection]:
    """Use as:  with connect() as conn: ...
    Saves (commits) on success, undoes (rolls back) on error, always closes.
    """
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
