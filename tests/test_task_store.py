import tempfile
import unittest
from pathlib import Path

from task_store import TaskStore


class TaskStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "tasks.db"
        self.store = TaskStore(self.database_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _create(self, **overrides):
        values = {
            "title": "Prepare release",
            "description": "Review the checklist",
            "assignee": "Sam",
            "status": "todo",
            "priority": "high",
            "due_date": "2026-12-20",
        }
        values.update(overrides)
        return self.store.create_task(values)

    def test_create_persists_task_and_applies_defaults(self):
        task = self.store.create_task({"title": "Write update"})

        reopened_store = TaskStore(self.database_path)
        self.assertEqual(reopened_store.get_task(task["id"])["title"], "Write update")
        self.assertEqual(task["status"], "todo")
        self.assertEqual(task["priority"], "medium")
        self.assertEqual(task["description"], "")
        self.assertIsNone(task["assignee"])
        self.assertIsNone(task["due_date"])

    def test_list_filters_by_status_and_assignee(self):
        self._create()
        self._create(title="Publish notes", status="done", assignee="Alex")
        self._create(title="Unassigned", assignee=None)

        matches = self.store.list_tasks(status="todo", assignee="Sam")
        self.assertEqual([task["title"] for task in matches], ["Prepare release"])

    def test_update_and_delete(self):
        task = self._create()
        updated = self.store.update_task(
            task["id"],
            {"status": "in_progress", "assignee": None, "due_date": None},
        )

        self.assertEqual(updated["status"], "in_progress")
        self.assertIsNone(updated["assignee"])
        self.assertIsNone(updated["due_date"])
        self.assertTrue(self.store.delete_task(task["id"]))
        self.assertFalse(self.store.delete_task(task["id"]))
        self.assertIsNone(self.store.get_task(task["id"]))

    def test_update_rejects_fields_outside_task_schema(self):
        with self.assertRaisesRegex(ValueError, "Unsupported task field"):
            self.store.update_task(1, {"created_at": "not allowed"})


if __name__ == "__main__":
    unittest.main()
