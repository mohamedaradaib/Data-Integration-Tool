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
            os.environ,
            {
                "TRACKER_DB_PATH": str(self.database_path),
                "OPENAI_API_KEY": "",
            },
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

    def test_ai_insights_requires_a_task_and_api_key(self):
        empty_result = self.client.post("/analytics/insights")
        self.assertEqual(empty_result.status_code, 400)

        self.client.post("/tasks", json={"title": "Prepare review"})
        missing_key = self.client.post("/analytics/insights")
        self.assertEqual(missing_key.status_code, 503)
        self.assertIn("OPENAI_API_KEY", missing_key.json()["detail"])

    def test_ai_insights_endpoint_returns_opt_in_result(self):
        self.client.post("/tasks", json={"title": "Prepare review"})
        with patch("main.generate_workload_insights", return_value="Review capacity"):
            result = self.client.post("/analytics/insights")

        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["insights"], "Review capacity")
        self.assertEqual(result.json()["task_count"], 1)
        self.assertEqual(result.json()["sampled_task_count"], 1)


if __name__ == "__main__":
    unittest.main()
