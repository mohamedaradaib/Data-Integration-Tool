import unittest

from analytics import summarize_deliveries


class StreamlitSmokeTests(unittest.TestCase):
    def test_empty_dashboard_metrics(self):
        result = summarize_deliveries([])
        self.assertEqual(result["total_deliveries"], 0)
        self.assertEqual(result["success_rate"], 0.0)
