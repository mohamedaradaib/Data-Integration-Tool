import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import psycopg

from main import app, password_hash


class DataIntegrationToolApiTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(
            os.environ,
            {
                "DATA_INTEGRATION_TOOL_DATABASE_URL":
                    "postgresql://postgres:postgres@localhost:5432/data_integration_tool",
                "DATA_INTEGRATION_TOOL_JWT_SECRET":
                    "test-secret-long-enough-for-hmac-sha256",
                "DATA_INTEGRATION_TOOL_ADMIN_EMAIL": "admin@example.com",
                "DATA_INTEGRATION_TOOL_ADMIN_PASSWORD": "test-password",
                "OPENAI_API_KEY": "",
            },
        )
        self.environment.start()
        self.context = TestClient(app)
        self.client = self.context.__enter__()
        with psycopg.connect(
            "postgresql://postgres:postgres@localhost:5432/data_integration_tool"
        ) as connection:
            connection.execute(
                "TRUNCATE TABLE audit_events, deliveries, integrations, users RESTART IDENTITY CASCADE"
            )
        app.state.store.create_user(
            "admin@example.com", password_hash("test-password"), "admin"
        )
        login = self.client.post(
            "/auth/login",
            json={"email": "admin@example.com", "password": "test-password"},
        )
        self.token = login.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self):
        self.context.__exit__(None, None, None)
        self.environment.stop()

    def test_health_auth_and_integration_flow(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        created = self.client.post(
            "/integrations",
            json={
                "name": "Customer Orders",
                "source": "orders-api",
                "destination": "warehouse-api",
                "protocol": "rest",
                "status": "active",
            },
            headers=self.headers,
        )
        self.assertEqual(created.status_code, 201)
        integration_id = created.json()["id"]

        delivery = self.client.post(
            "/deliveries",
            json={
                "integration_id": integration_id,
                "external_id": "order-100",
                "payload": {"order_id": "100", "total": 42.5},
                "idempotency_key": "order-100-key",
                "max_attempts": 3,
            },
            headers=self.headers,
        )
        self.assertEqual(delivery.status_code, 202)
        delivery_id = delivery.json()["id"]

        duplicate = self.client.post(
            "/deliveries",
            json={
                "integration_id": integration_id,
                "external_id": "order-100",
                "payload": {"order_id": "100", "total": 42.5},
                "idempotency_key": "order-100-key",
            },
            headers=self.headers,
        )
        self.assertTrue(duplicate.json()["duplicate"])

        failed = self.client.post(
            f"/deliveries/{delivery_id}/attempt",
            json={"succeeded": False, "error": "destination unavailable"},
            headers=self.headers,
        )
        self.assertEqual(failed.json()["status"], "queued")
        retried = self.client.post(
            f"/deliveries/{delivery_id}/retry",
            headers=self.headers,
        )
        self.assertEqual(retried.status_code, 200)

        audit = self.client.get("/audit", headers=self.headers)
        self.assertGreaterEqual(len(audit.json()), 3)

    def test_auth_and_delivery_validation(self):
        denied = self.client.post(
            "/integrations",
            json={
                "name": "Denied",
                "source": "api",
                "destination": "api",
                "protocol": "rest",
            },
        )
        self.assertEqual(denied.status_code, 401)

        invalid = self.client.post(
            "/deliveries",
            json={
                "integration_id": 999,
                "external_id": "missing",
                "payload": {},
                "idempotency_key": "missing-key",
            },
            headers=self.headers,
        )
        self.assertEqual(invalid.status_code, 404)

    def test_analytics(self):
        metrics = self.client.get("/analytics")
        self.assertEqual(metrics.status_code, 200)
        self.assertEqual(metrics.json()["total_deliveries"], 0)
        self.assertEqual(metrics.json()["success_rate"], 0.0)


if __name__ == "__main__":
    unittest.main()
