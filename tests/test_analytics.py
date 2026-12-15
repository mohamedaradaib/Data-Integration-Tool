import unittest

from analytics import summarize_deliveries


class DeliveryAnalyticsTests(unittest.TestCase):
    def test_summarizes_success_failure_and_statuses(self):
        deliveries = [
            {"status": "succeeded"},
            {"status": "failed"},
            {"status": "dead_letter"},
            {"status": "queued"},
        ]
        result = summarize_deliveries(deliveries)
        self.assertEqual(result["success_rate"], 25.0)
        self.assertEqual(result["failed"], 2)
        self.assertEqual(result["status_counts"]["queued"], 1)

    def test_empty_delivery_metrics(self):
        result = summarize_deliveries([])
        self.assertEqual(result["total_deliveries"], 0)
        self.assertEqual(result["success_rate"], 0.0)
