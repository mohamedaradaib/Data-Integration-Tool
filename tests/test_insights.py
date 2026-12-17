import os
import unittest
from unittest.mock import Mock, patch

from insights import AIInsightsNotConfigured, generate_delivery_insights


class GenerateDeliveryInsightsTests(unittest.TestCase):
    def test_requires_api_key(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            with self.assertRaisesRegex(AIInsightsNotConfigured, "OPENAI_API_KEY"):
                generate_delivery_insights([])

    def test_generates_delivery_diagnostic(self):
        client = Mock()
        client.responses.create.return_value.output_text = "Investigate repeated destination failures."
        delivery = {
            "external_id": "order-100",
            "integration_name": "Customer Orders",
            "status": "failed",
            "attempts": 3,
            "error": "destination unavailable",
        }
        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}),
            patch("insights.OpenAI", return_value=client),
        ):
            result = generate_delivery_insights([delivery])
        self.assertEqual(result, "Investigate repeated destination failures.")
