import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

# Simulate unavailable MLflow and load the bundled model.
with patch(
    "mlflow.tracking.MlflowClient.get_model_version_by_alias",
    side_effect=RuntimeError("MLflow unavailable in CI")
):
    from src import predict as api

from src import monitoring


class TestAPI(unittest.TestCase):

    def setUp(self):
        self.client = TestClient(api.app)

        self.payload = json.loads(
            Path("tests/fixtures/order.json").read_text()
        )

    def test_health(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["model_loaded"])

    def test_undelivered_order(self):
        self.payload["order_delivered_customer_date"] = None

        response = self.client.post(
            "/predict", json=self.payload
        )

        self.assertEqual(response.status_code, 422)

    def test_empty_order_items(self):
        self.payload["items_data"] = []

        response = self.client.post(
            "/predict", json=self.payload
        )

        self.assertEqual(response.status_code, 422)

    def test_prediction_and_logging(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"

            with patch.object(monitoring, "EVENTS_PATH", str(path)):
                response = self.client.post(
                    "/predict", json=self.payload
                )

                self.assertEqual(
                    response.status_code, 200, response.text
                )

                prediction = response.json()["prediction"]

                self.assertTrue(
                    0 <= prediction["probability"] <= 1
                )

                self.assertEqual(
                    prediction["is_bad_review"],
                    prediction["probability"] >= prediction["threshold"]
                )

                event = json.loads(path.read_text().strip())

                self.assertEqual(event["order_id"], self.payload["order_id"])
                self.assertEqual(len(event["features"]), 26)
                self.assertEqual(
                    event["model_version"],
                    prediction["model_version"]
                )

    def test_pipeline_consistency(self):
        payload = api.OrderPayload(**self.payload)
        df = pd.DataFrame([payload.model_dump()])

        expected = api.pipeline.predict_proba(df)[0, 1]

        result, enriched = api.predict(df)

        self.assertAlmostEqual(
            result["probability"], float(expected), places=6
        )

        self.assertEqual(len(enriched), 1)


if __name__ == "__main__":
    unittest.main()