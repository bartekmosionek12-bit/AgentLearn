import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from adr.io import dumps, loads


@contextmanager
def database():
    path = Path(os.environ.get("ADR_DB", "data/projects.sqlite3"))
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
        with conn:
            yield conn
    finally:
        conn.close()


def save(project):
    with database() as conn:
        conn.execute("INSERT INTO projects VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                     (project.id, dumps(project)))


def read(project_id):
    with database() as conn:
        row = conn.execute("SELECT body FROM projects WHERE id=?", (project_id,)).fetchone()
    return loads(row[0]) if row else None


def list_projects():
    with database() as conn:
        rows = conn.execute("SELECT id, body FROM projects ORDER BY id").fetchall()
    return [{"id": key, "name": loads(body).name} for key, body in rows]
