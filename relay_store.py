from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Iterator


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RelayStore:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('admin', 'operator', 'viewer')),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS integrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    source TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    protocol TEXT NOT NULL CHECK (protocol IN ('rest', 'webhook', 'file')),
                    status TEXT NOT NULL CHECK (status IN ('active', 'paused', 'disabled')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS deliveries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    integration_id INTEGER NOT NULL REFERENCES integrations(id) ON DELETE CASCADE,
                    external_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('queued', 'processing', 'succeeded', 'failed', 'dead_letter')),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 5,
                    error TEXT,
                    idempotency_key TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(integration_id, idempotency_key)
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id INTEGER,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS deliveries_status_idx ON deliveries(status);
                CREATE INDEX IF NOT EXISTS deliveries_integration_idx ON deliveries(integration_id);
                CREATE INDEX IF NOT EXISTS audit_entity_idx ON audit_events(entity_type, entity_id);
                """
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _dict(row: sqlite3.Row | None) -> dict | None:
        return dict(row) if row is not None else None

    def get_user_by_email(self, email: str) -> dict | None:
        with self._connect() as connection:
            return self._dict(connection.execute(
                "SELECT * FROM users WHERE email = ?", (email.strip().lower(),)
            ).fetchone())

    def create_user(self, email: str, password_hash: str, role: str = "viewer") -> dict:
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO users (email, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
                (email.strip().lower(), password_hash, role, utc_now()),
            )
            row = connection.execute(
                "SELECT * FROM users WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return dict(row)

    def list_integrations(self) -> list[dict]:
        with self._connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM integrations ORDER BY name"
            ).fetchall()]

    def get_integration(self, integration_id: int) -> dict | None:
        with self._connect() as connection:
            return self._dict(connection.execute(
                "SELECT * FROM integrations WHERE id = ?", (integration_id,)
            ).fetchone())

    def create_integration(self, values: dict) -> dict:
        now = utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT INTO integrations
                   (name, source, destination, protocol, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    values["name"], values["source"], values["destination"],
                    values["protocol"], values.get("status", "active"), now, now,
                ),
            )
            row = connection.execute(
                "SELECT * FROM integrations WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return dict(row)

    def update_integration(self, integration_id: int, updates: dict) -> dict | None:
        allowed = {"name", "source", "destination", "protocol", "status"}
        if not set(updates).issubset(allowed):
            raise ValueError("Unsupported integration field")
        if not updates:
            return self.get_integration(integration_id)
        updates = {**updates, "updated_at": utc_now()}
        assignments = ", ".join(f"{field} = ?" for field in updates)
        with self._connect() as connection:
            cursor = connection.execute(
                f"UPDATE integrations SET {assignments} WHERE id = ?",
                (*updates.values(), integration_id),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM integrations WHERE id = ?", (integration_id,)
            ).fetchone()
        return dict(row)

    def create_delivery(self, values: dict) -> tuple[dict | None, bool]:
        now = utc_now()
        with self._connect() as connection:
            existing = connection.execute(
                """SELECT * FROM deliveries
                   WHERE integration_id = ? AND idempotency_key = ?""",
                (values["integration_id"], values["idempotency_key"]),
            ).fetchone()
            if existing is not None:
                return dict(existing), True
            cursor = connection.execute(
                """INSERT INTO deliveries
                   (integration_id, external_id, payload, status, attempts, max_attempts,
                    error, idempotency_key, created_at, updated_at)
                   VALUES (?, ?, ?, 'queued', 0, ?, NULL, ?, ?, ?)""",
                (
                    values["integration_id"], values["external_id"], values["payload"],
                    values.get("max_attempts", 5), values["idempotency_key"], now, now,
                ),
            )
            row = connection.execute(
                "SELECT * FROM deliveries WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return dict(row), False

    def list_deliveries(self, status: str | None = None) -> list[dict]:
        conditions = " WHERE d.status = ?" if status else ""
        parameters = (status,) if status else ()
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT d.*, i.name AS integration_name
                   FROM deliveries d JOIN integrations i ON i.id = d.integration_id"""
                + conditions
                + " ORDER BY d.created_at DESC, d.id DESC",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

    def get_delivery(self, delivery_id: int) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT d.*, i.name AS integration_name
                   FROM deliveries d JOIN integrations i ON i.id = d.integration_id
                   WHERE d.id = ?""",
                (delivery_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def retry_delivery(self, delivery_id: int) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM deliveries WHERE id = ?", (delivery_id,)
            ).fetchone()
            if row is None:
                return None
            if row["attempts"] >= row["max_attempts"]:
                status = "dead_letter"
            else:
                status = "queued"
            connection.execute(
                """UPDATE deliveries SET status = ?, error = NULL, updated_at = ?
                   WHERE id = ?""",
                (status, utc_now(), delivery_id),
            )
            updated = connection.execute(
                "SELECT * FROM deliveries WHERE id = ?", (delivery_id,)
            ).fetchone()
        return dict(updated)

    def record_attempt(self, delivery_id: int, succeeded: bool, error: str | None = None) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM deliveries WHERE id = ?", (delivery_id,)
            ).fetchone()
            if row is None:
                return None
            attempts = row["attempts"] + 1
            status = "succeeded" if succeeded else (
                "dead_letter" if attempts >= row["max_attempts"] else "queued"
            )
            connection.execute(
                """UPDATE deliveries
                   SET status = ?, attempts = ?, error = ?, updated_at = ?
                   WHERE id = ?""",
                (status, attempts, error, utc_now(), delivery_id),
            )
            updated = connection.execute(
                "SELECT * FROM deliveries WHERE id = ?", (delivery_id,)
            ).fetchone()
        return dict(updated)

    def add_audit(self, actor: str, action: str, entity_type: str, entity_id: int | None, metadata: dict) -> dict:
        import json
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT INTO audit_events
                   (actor, action, entity_type, entity_id, metadata, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (actor, action, entity_type, entity_id, json.dumps(metadata), utc_now()),
            )
            row = connection.execute(
                "SELECT * FROM audit_events WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
        return dict(row)

    def list_audit(self, limit: int = 100) -> list[dict]:
        with self._connect() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM audit_events ORDER BY created_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()]

    def analytics(self) -> dict:
        with self._connect() as connection:
            integrations = [dict(row) for row in connection.execute(
                "SELECT * FROM integrations"
            ).fetchall()]
            deliveries = [dict(row) for row in connection.execute(
                "SELECT * FROM deliveries"
            ).fetchall()]
        statuses = ("queued", "processing", "succeeded", "failed", "dead_letter")
        return {
            "total_integrations": len(integrations),
            "active_integrations": sum(row["status"] == "active" for row in integrations),
            "total_deliveries": len(deliveries),
            "status_counts": {
                status: sum(row["status"] == status for row in deliveries)
                for status in statuses
            },
            "success_rate": round(
                sum(row["status"] == "succeeded" for row in deliveries)
                / len(deliveries) * 100,
                1,
            ) if deliveries else 0.0,
        }
