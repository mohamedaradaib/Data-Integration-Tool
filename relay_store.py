from contextlib import contextmanager
from datetime import datetime, timezone
import json
from typing import Iterator

import psycopg
from psycopg.rows import dict_row


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RelayStore:
    def __init__(self, database_url: str):
        self.database_url = database_url
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id SERIAL PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('admin', 'operator', 'viewer')),
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS integrations (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    source TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    protocol TEXT NOT NULL CHECK (protocol IN ('rest', 'webhook', 'file')),
                    status TEXT NOT NULL CHECK (status IN ('active', 'paused', 'disabled')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS deliveries (
                    id SERIAL PRIMARY KEY,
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
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    id SERIAL PRIMARY KEY,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id INTEGER,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute("CREATE INDEX IF NOT EXISTS deliveries_status_idx ON deliveries(status)")
            connection.execute("CREATE INDEX IF NOT EXISTS deliveries_integration_idx ON deliveries(integration_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS audit_entity_idx ON audit_events(entity_type, entity_id)")

    @contextmanager
    def _connect(self) -> Iterator[psycopg.Connection]:
        connection = psycopg.connect(self.database_url, row_factory=dict_row)
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _dict(row: dict | None) -> dict | None:
        return dict(row) if row is not None else None

    def get_user_by_email(self, email: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE email = %s", (email.strip().lower(),)
            ).fetchone()
            return self._dict(row)

    def create_user(self, email: str, password_hash: str, role: str = "viewer") -> dict:
        with self._connect() as connection:
            row = connection.execute(
                """
                INSERT INTO users (email, password_hash, role, created_at)
                VALUES (%s, %s, %s, %s)
                RETURNING *
                """,
                (email.strip().lower(), password_hash, role, utc_now()),
            ).fetchone()
            return dict(row)

    def list_integrations(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM integrations ORDER BY name"
            ).fetchall()
            return [dict(row) for row in rows]

    def get_integration(self, integration_id: int) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM integrations WHERE id = %s", (integration_id,)
            ).fetchone()
            return self._dict(row)

    def create_integration(self, values: dict) -> dict:
        now = utc_now()
        with self._connect() as connection:
            row = connection.execute(
                """
                INSERT INTO integrations
                    (name, source, destination, protocol, status, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (
                    values["name"],
                    values["source"],
                    values["destination"],
                    values["protocol"],
                    values.get("status", "active"),
                    now,
                    now,
                ),
            ).fetchone()
            return dict(row)

    def update_integration(self, integration_id: int, updates: dict) -> dict | None:
        allowed = {"name", "source", "destination", "protocol", "status"}
        if not set(updates).issubset(allowed):
            raise ValueError("Unsupported integration field")
        if not updates:
            return self.get_integration(integration_id)
        updates = {**updates, "updated_at": utc_now()}
        assignments = ", ".join(f"{field} = %s" for field in updates)
        with self._connect() as connection:
            row = connection.execute(
                f"UPDATE integrations SET {assignments} WHERE id = %s RETURNING *",
                (*updates.values(), integration_id),
            ).fetchone()
            return self._dict(row)

    def create_delivery(self, values: dict) -> tuple[dict | None, bool]:
        now = utc_now()
        with self._connect() as connection:
            row = connection.execute(
                """
                INSERT INTO deliveries
                    (integration_id, external_id, payload, status, attempts, max_attempts,
                     error, idempotency_key, created_at, updated_at)
                VALUES (%s, %s, %s, 'queued', 0, %s, NULL, %s, %s, %s)
                ON CONFLICT (integration_id, idempotency_key) DO NOTHING
                RETURNING *
                """,
                (
                    values["integration_id"],
                    values["external_id"],
                    values["payload"],
                    values.get("max_attempts", 5),
                    values["idempotency_key"],
                    now,
                    now,
                ),
            ).fetchone()
            if row is not None:
                return dict(row), False
            existing = connection.execute(
                """
                SELECT * FROM deliveries
                WHERE integration_id = %s AND idempotency_key = %s
                """,
                (values["integration_id"], values["idempotency_key"]),
            ).fetchone()
            return dict(existing), True

    def list_deliveries(self, status: str | None = None) -> list[dict]:
        with self._connect() as connection:
            if status:
                rows = connection.execute(
                    """
                    SELECT d.*, i.name AS integration_name
                    FROM deliveries d JOIN integrations i ON i.id = d.integration_id
                    WHERE d.status = %s
                    ORDER BY d.created_at DESC, d.id DESC
                    """,
                    (status,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT d.*, i.name AS integration_name
                    FROM deliveries d JOIN integrations i ON i.id = d.integration_id
                    ORDER BY d.created_at DESC, d.id DESC
                    """
                ).fetchall()
            return [dict(row) for row in rows]

    def get_delivery(self, delivery_id: int) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT d.*, i.name AS integration_name
                FROM deliveries d JOIN integrations i ON i.id = d.integration_id
                WHERE d.id = %s
                """,
                (delivery_id,),
            ).fetchone()
            return self._dict(row)

    def retry_delivery(self, delivery_id: int) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM deliveries WHERE id = %s", (delivery_id,)
            ).fetchone()
            if row is None:
                return None
            status = "dead_letter" if row["attempts"] >= row["max_attempts"] else "queued"
            updated = connection.execute(
                """
                UPDATE deliveries
                SET status = %s, error = NULL, updated_at = %s
                WHERE id = %s
                RETURNING *
                """,
                (status, utc_now(), delivery_id),
            ).fetchone()
            return self._dict(updated)

    def record_attempt(self, delivery_id: int, succeeded: bool, error: str | None = None) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM deliveries WHERE id = %s", (delivery_id,)
            ).fetchone()
            if row is None:
                return None
            attempts = row["attempts"] + 1
            status = "succeeded" if succeeded else (
                "dead_letter" if attempts >= row["max_attempts"] else "queued"
            )
            updated = connection.execute(
                """
                UPDATE deliveries
                SET status = %s, attempts = %s, error = %s, updated_at = %s
                WHERE id = %s
                RETURNING *
                """,
                (status, attempts, error, utc_now(), delivery_id),
            ).fetchone()
            return self._dict(updated)

    def add_audit(self, actor: str, action: str, entity_type: str, entity_id: int | None, metadata: dict) -> dict:
        with self._connect() as connection:
            row = connection.execute(
                """
                INSERT INTO audit_events
                    (actor, action, entity_type, entity_id, metadata, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING *
                """,
                (actor, action, entity_type, entity_id, json.dumps(metadata), utc_now()),
            ).fetchone()
            return dict(row)

    def list_audit(self, limit: int = 100) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM audit_events
                ORDER BY created_at DESC, id DESC
                LIMIT %s
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def analytics(self) -> dict:
        with self._connect() as connection:
            integrations = connection.execute(
                "SELECT * FROM integrations"
            ).fetchall()
            deliveries = connection.execute(
                "SELECT * FROM deliveries"
            ).fetchall()
        integrations = [dict(row) for row in integrations]
        deliveries = [dict(row) for row in deliveries]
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
