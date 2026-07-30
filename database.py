"""
database.py — the repository module.

Every line that talks to the database lives here, and only here.
main.py never sees SQL; it only calls these functions.

Swapped from A2's sqlite3 to psycopg + PostgreSQL. All queries use
parameterized placeholders (%s) — never string-built SQL.
"""

import os
import time
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ["DATABASE_URL"]


def get_connection():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def _get_connection_with_retry(attempts: int = 10, delay_seconds: float = 2.0):
    """Postgres can still be initializing when this app's container starts
    (compose's healthcheck normally prevents this, but this is a cheap
    safety net for `docker run` or a slow first boot)."""
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            return get_connection()
        except psycopg.OperationalError as exc:
            last_error = exc
            print(f"Database not ready yet (attempt {attempt}/{attempts}): {exc}")
            time.sleep(delay_seconds)
    raise last_error


def init_db():
    """Create the tasks table if missing, then seed 3 tasks — but only
    the first time the table is empty (same rule as A2)."""
    conn = _get_connection_with_retry()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id     SERIAL PRIMARY KEY,
            title  TEXT NOT NULL,
            done   BOOLEAN NOT NULL DEFAULT false
        )
        """
    )

    cur.execute("SELECT COUNT(*) AS count FROM tasks")
    count = cur.fetchone()["count"]

    if count == 0:
        seed = [
            ("Learn FastAPI", False),
            ("Build CRUD API", False),
            ("Deploy to production", False),
        ]
        for title, done in seed:
            cur.execute(
                "INSERT INTO tasks (title, done) VALUES (%s, %s)", (title, done)
            )

    conn.commit()
    cur.close()
    conn.close()


def get_all_tasks():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM tasks ORDER BY id")
    tasks = cur.fetchall()
    cur.close()
    conn.close()
    return tasks


def get_task(task_id: int):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM tasks WHERE id = %s", (task_id,))
    task = cur.fetchone()
    cur.close()
    conn.close()
    return task


def create_task(title: str, done: bool = False):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO tasks (title, done) VALUES (%s, %s) RETURNING *",
        (title, done),
    )
    new_task = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return new_task


def update_task(task_id: int, title: str | None, done: bool | None):
    """Partial update, same as A2: only overwrite fields that were sent.
    Returns None if the task doesn't exist."""
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT * FROM tasks WHERE id = %s", (task_id,))
    existing = cur.fetchone()
    if existing is None:
        cur.close()
        conn.close()
        return None

    new_title = title if title is not None else existing["title"]
    new_done = done if done is not None else existing["done"]

    cur.execute(
        "UPDATE tasks SET title = %s, done = %s WHERE id = %s RETURNING *",
        (new_title, new_done, task_id),
    )
    updated = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()
    return updated


def delete_task(task_id: int) -> bool:
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("SELECT id FROM tasks WHERE id = %s", (task_id,))
    existing = cur.fetchone()
    if existing is None:
        cur.close()
        conn.close()
        return False

    cur.execute("DELETE FROM tasks WHERE id = %s", (task_id,))
    conn.commit()
    cur.close()
    conn.close()
    return True


def ping():
    """Used by /health to confirm the database is reachable."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT 1")
    cur.close()
    conn.close()
