import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from config import settings


BASE_DIR = Path(__file__).resolve().parents[1]


def _db_path() -> Path:
    db_url = settings.DB_URL
    if db_url.startswith("sqlite:///"):
        raw_path = db_url.removeprefix("sqlite:///")
        path = Path(raw_path)
        return path if path.is_absolute() else BASE_DIR / path
    return BASE_DIR / "trustengine.db"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    _db_path().parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                handle TEXT NOT NULL,
                platform TEXT NOT NULL,
                enrolled_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_type TEXT NOT NULL,
                platform TEXT,
                status TEXT NOT NULL,
                score REAL NOT NULL,
                label TEXT,
                model_version TEXT,
                signals_json TEXT,
                request_id TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
