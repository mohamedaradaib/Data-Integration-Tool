import unittest
from datetime import date

from analytics import analyze_tasks


class AnalyzeTasksTests(unittest.TestCase):
    def test_computes_completion_overdue_priority_and_workload_metrics(self):
        tasks = [
            {
                "status": "done",
                "priority": "high",
                "assignee": "Morgan",
                "due_date": "2026-12-01",
            },
            {
                "status": "todo",
                "priority": "high",
                "assignee": "Morgan",
                "due_date": "2026-12-12",
            },
            {
                "status": "in_progress",
                "priority": "medium",
                "assignee": None,
                "due_date": None,
            },
        ]

        result = analyze_tasks(tasks, today=date(2026, 12, 13))

        self.assertEqual(result["completion_rate"], 33.3)
        self.assertEqual(result["overdue_tasks"], 1)
        self.assertEqual(result["high_priority_open_tasks"], 1)
        self.assertEqual(result["unassigned_open_tasks"], 1)
        self.assertEqual(
            result["workload_by_assignee"], {"Morgan": 1, "Unassigned": 1}
        )

    def test_empty_workload_has_zero_completion_rate(self):
        result = analyze_tasks([], today=date(2026, 12, 13))

        self.assertEqual(result["completion_rate"], 0.0)
        self.assertEqual(result["overdue_tasks"], 0)
        self.assertEqual(result["workload_by_assignee"], {})


if __name__ == "__main__":
    unittest.main()
