import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app


class TaskApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "api.db"
        self.environment = patch.dict(
            os.environ, {"TRACKER_DB_PATH": str(self.database_path)}
        )
        self.environment.start()
        self.client_context = TestClient(app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.environment.stop()
        self.temp_dir.cleanup()

    def test_create_filter_update_and_delete_task(self):
        created = self.client.post(
            "/tasks",
            json={
                "title": "  Plan sprint  ",
                "assignee": "  Priya ",
                "priority": "high",
                "due_date": "2026-12-22",
            },
        )
        self.assertEqual(created.status_code, 201)
        task = created.json()
        self.assertEqual(task["title"], "Plan sprint")
        self.assertEqual(task["assignee"], "Priya")

        filtered = self.client.get("/tasks", params={"status": "todo", "assignee": "Priya"})
        self.assertEqual([item["id"] for item in filtered.json()], [task["id"]])
        self.assertEqual(
            self.client.get("/tasks", params={"status": "done"}).json(), []
        )

        updated = self.client.patch(
            f'/tasks/{task["id"]}',
            json={"status": "in_progress", "assignee": None},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["status"], "in_progress")
        self.assertIsNone(updated.json()["assignee"])

        self.assertEqual(self.client.delete(f'/tasks/{task["id"]}').status_code, 204)
        self.assertEqual(self.client.delete(f'/tasks/{task["id"]}').status_code, 404)

    def test_rejects_invalid_and_empty_updates(self):
        self.assertEqual(self.client.post("/tasks", json={"title": "   "}).status_code, 422)
        task = self.client.post("/tasks", json={"title": "Valid"}).json()
        self.assertEqual(self.client.patch(f'/tasks/{task["id"]}', json={}).status_code, 400)
        self.assertEqual(
            self.client.patch(f'/tasks/{task["id"]}', json={"status": None}).status_code,
            422,
        )
        self.assertEqual(
            self.client.patch(f'/tasks/{task["id"]}', json={"made_up": "value"}).status_code,
            422,
        )

    def test_health_endpoint(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

if __name__ == "__main__":
    unittest.main()
