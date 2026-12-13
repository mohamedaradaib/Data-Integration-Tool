import unittest

from streamlit_app import filter_tasks


class FilterTasksTests(unittest.TestCase):
    def setUp(self):
        self.tasks = [
            {
                "title": "Plan product launch",
                "description": "Review the launch checklist",
                "assignee": "Morgan",
                "status": "in_progress",
            },
            {
                "title": "Update onboarding",
                "description": "Revise team documentation",
                "assignee": "Riley",
                "status": "done",
            },
        ]

    def test_search_matches_title_description_and_assignee_case_insensitively(self):
        for query in ("PRODUCT", "checklist", "mOrGaN"):
            with self.subTest(query=query):
                self.assertEqual(
                    [task["title"] for task in filter_tasks(self.tasks, search=query)],
                    ["Plan product launch"],
                )

    def test_status_and_search_filters_are_combined(self):
        result = filter_tasks(self.tasks, search="team", status="done")

        self.assertEqual([task["title"] for task in result], ["Update onboarding"])

    def test_empty_filters_return_all_tasks(self):
        self.assertEqual(filter_tasks(self.tasks), self.tasks)


if __name__ == "__main__":
    unittest.main()
