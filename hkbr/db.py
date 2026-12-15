"""Database connection. Settings come from .env (see .env.example)."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "sql"


def load_env(path: Path = ROOT / ".env") -> None:
    """Read KEY=VALUE lines into the environment without overriding what is set."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def connect(**kwargs) -> psycopg.Connection:
    """Connect with the PG* settings from .env (PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD).

    The session time zone is UTC, so dates taken from download times match the
    snapshot folder names (data/raw/<UTC date>) whatever the server's own zone.
    """
    load_env()
    kwargs.setdefault("options", "-c TimeZone=UTC")
    return psycopg.connect("", **kwargs)


def run_sql_file(conn: psycopg.Connection, name: str) -> None:
    conn.execute((SQL_DIR / name).read_text(encoding="utf-8"))
