import json
import os
import unittest
from unittest.mock import Mock, patch

from ai_insights import AIInsightsNotConfigured, generate_workload_insights


class GenerateWorkloadInsightsTests(unittest.TestCase):
    def test_requires_an_api_key(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            with self.assertRaisesRegex(AIInsightsNotConfigured, "OPENAI_API_KEY"):
                generate_workload_insights([])

    def test_sends_only_minimized_task_metadata_on_request(self):
        client = Mock()
        client.responses.create.return_value.output_text = "Work is evenly distributed."
        task = {
            "title": "Review release",
            "description": "Internal confidential notes",
            "assignee": "Morgan",
            "status": "in_progress",
            "priority": "high",
            "due_date": "2026-12-20",
        }

        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}),
            patch("ai_insights.OpenAI", return_value=client) as openai,
        ):
            result = generate_workload_insights([task])

        self.assertEqual(result, "Work is evenly distributed.")
        openai.assert_called_once_with(api_key="test-key", timeout=30.0)
        input_data = json.loads(client.responses.create.call_args.kwargs["input"])
        self.assertEqual(input_data["analytics_for_all_tasks"]["total_tasks"], 1)
        self.assertEqual(input_data["up_to_100_most_recent_tasks"][0]["title"], task["title"])
        self.assertNotIn("description", input_data["up_to_100_most_recent_tasks"][0])


if __name__ == "__main__":
    unittest.main()
