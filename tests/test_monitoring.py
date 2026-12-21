import unittest

import numpy as np
import pandas as pd

from src.drift_exporter import calculate_psi, calculate_tvd
from src.performance import calculate_performance


class TestDrift(unittest.TestCase):

    def test_no_drift(self):
        reference = pd.Series(np.arange(1000))

        score = calculate_psi(reference, reference)

        self.assertAlmostEqual(score, 0.0)

    def test_numeric_drift(self):
        rng = np.random.default_rng(42)

        reference = pd.Series(rng.normal(0, 1, 10000))
        current = pd.Series(rng.normal(2, 1, 1000))

        score = calculate_psi(reference, current)

        self.assertGreater(score, 0.25)

    def test_categorical_drift(self):
        reference = pd.Series(["SP"] * 80 + ["RJ"] * 20)
        current = pd.Series(["SP"] * 20 + ["RJ"] * 80)

        score = calculate_tvd(reference, current)

        self.assertAlmostEqual(score, 0.6)


class TestPerformance(unittest.TestCase):

    def setUp(self):
        self.events = pd.DataFrame({
            "order_id": ["order_1", "order_2"],
            "probability": [0.6, 0.4],
            "is_bad_review": [True, False],
            "model_version": ["2", "2"]
        })

        self.labels = pd.DataFrame({
            "order_id": ["order_1", "order_2"],
            "is_bad_review": [1, 0],
            "review_creation_date": [
                "2018-06-01", "2018-06-05"
            ]
        })

    def test_delayed_labels(self):
        result = calculate_performance(
            self.events, self.labels, "2018-06-02"
        )

        self.assertEqual(result["labeled_count"], 1)
        self.assertAlmostEqual(result["coverage"], 0.5)

    def test_full_coverage(self):
        result = calculate_performance(
            self.events, self.labels, "2018-06-06"
        )

        self.assertAlmostEqual(result["coverage"], 1.0)
        self.assertAlmostEqual(result["pr_auc"], 1.0)
        self.assertAlmostEqual(result["roc_auc"], 1.0)

    def test_real_prediction_decision(self):
        events = self.events.copy()
        events["probability"] = [0.4, 0.4]

        result = calculate_performance(
            events, self.labels, "2018-06-06"
        )

        self.assertAlmostEqual(result["precision"], 1.0)
        self.assertAlmostEqual(result["recall"], 1.0)


if __name__ == "__main__":
    unittest.main()