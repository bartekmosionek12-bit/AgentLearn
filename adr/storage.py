import os
import json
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
        conn.execute("""CREATE TABLE IF NOT EXISTS lesson_progress (
            id TEXT PRIMARY KEY, version INTEGER NOT NULL, attempts INTEGER NOT NULL,
            completed INTEGER NOT NULL, last_attempt_at TEXT NOT NULL,
            completed_at TEXT, project TEXT NOT NULL, result TEXT NOT NULL)""")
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


def save_attempt(lesson_id, project, result):
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    version, passed = result["lesson_version"], int(result["passed"])
    with database() as conn:
        conn.execute("""INSERT INTO lesson_progress VALUES (?, ?, 1, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
            attempts=CASE WHEN version=excluded.version THEN attempts+1 ELSE 1 END,
            completed=CASE WHEN version=excluded.version THEN MAX(completed,excluded.completed)
                           ELSE excluded.completed END,
            completed_at=CASE WHEN version=excluded.version THEN COALESCE(completed_at,excluded.completed_at)
                              ELSE excluded.completed_at END,
            version=excluded.version, last_attempt_at=excluded.last_attempt_at,
            project=excluded.project, result=excluded.result""",
                     (lesson_id, version, passed, now, now if passed else None,
                      dumps(project), json.dumps(result, ensure_ascii=False)))


def lesson_progress(lesson_id=None):
    with database() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM lesson_progress" + (" WHERE id=?" if lesson_id else " ORDER BY id"),
                            (lesson_id,) if lesson_id else ()).fetchall()
    return [{**dict(row), "completed": bool(row["completed"]),
             "project": json.loads(row["project"]), "result": json.loads(row["result"])} for row in rows]
