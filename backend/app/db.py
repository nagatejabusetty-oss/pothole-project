"""Database connection pool. Rows come back as dicts.

    with connect() as conn:            # commits at the end, rolls back on error
        conn.execute("SELECT ... %s", (x,)).fetchone()
"""
import threading
from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import settings

_pool: ConnectionPool | None = None
_lock = threading.Lock()


def get_pool() -> ConnectionPool:
    global _pool
    with _lock:
        if _pool is None:
            _pool = ConnectionPool(settings.database_url, min_size=1, max_size=10,
                                   kwargs={"row_factory": dict_row}, open=True)
    return _pool


def close_pool() -> None:
    global _pool
    with _lock:
        if _pool is not None:
            _pool.close()
            _pool = None


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    with get_pool().connection() as conn:
        yield conn


def get_setting(conn: psycopg.Connection, key: str) -> float:
    """Numeric setting from the settings table (all current settings are numbers)."""
    row = conn.execute("SELECT value FROM settings WHERE key = %s", (key,)).fetchone()
    if row is None:
        raise RuntimeError(f"setting {key!r} is missing (run python -m db.migrate)")
    return float(row["value"])
