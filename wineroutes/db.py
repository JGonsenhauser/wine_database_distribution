"""SQLite connection helper."""
import sqlite3
from pathlib import Path

from wineroutes.paths import DB_PATH, ensure_dirs
from wineroutes.store.schema import ensure_schema


def get_db(db_path=None) -> sqlite3.Connection:
    ensure_dirs()
    path = Path(db_path) if db_path else DB_PATH
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    ensure_schema(conn)
    return conn
