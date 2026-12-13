from contextlib import contextmanager
from datetime import datetime, timezone
import sqlite3
from pathlib import Path
from typing import Iterator


class TaskStore:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    assignee TEXT,
                    status TEXT NOT NULL CHECK (status IN ('todo', 'in_progress', 'done')),
                    priority TEXT NOT NULL CHECK (priority IN ('low', 'medium', 'high')),
                    due_date TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS tasks_status_idx ON tasks(status)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS tasks_assignee_idx ON tasks(assignee)"
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _as_dict(row: sqlite3.Row | None) -> dict | None:
        return dict(row) if row is not None else None

    def list_tasks(
        self, status: str | None = None, assignee: str | None = None
    ) -> list[dict]:
        conditions = []
        parameters: list[str] = []
        if status:
            conditions.append("status = ?")
            parameters.append(status)
        if assignee and assignee.strip():
            conditions.append("assignee = ?")
            parameters.append(assignee.strip())
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM tasks{where} ORDER BY created_at DESC, id DESC",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

    def get_task(self, task_id: int) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return self._as_dict(row)

    def create_task(self, values: dict) -> dict:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO tasks (
                    title, description, assignee, status, priority, due_date,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    values["title"],
                    values.get("description", ""),
                    values.get("assignee"),
                    values.get("status", "todo"),
                    values.get("priority", "medium"),
                    values.get("due_date"),
                    now,
                    now,
                ),
            )
            task_id = cursor.lastrowid
            row = connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return dict(row)

    def update_task(self, task_id: int, updates: dict) -> dict | None:
        if not updates:
            return self.get_task(task_id)
        allowed_fields = {
            "title",
            "description",
            "assignee",
            "status",
            "priority",
            "due_date",
        }
        if not set(updates).issubset(allowed_fields):
            raise ValueError("Unsupported task field")

        updates = {**updates, "updated_at": datetime.now(timezone.utc).isoformat()}
        assignments = ", ".join(f"{field} = ?" for field in updates)
        with self._connect() as connection:
            cursor = connection.execute(
                f"UPDATE tasks SET {assignments} WHERE id = ?",
                (*updates.values(), task_id),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return dict(row)

    def delete_task(self, task_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cursor.rowcount > 0
