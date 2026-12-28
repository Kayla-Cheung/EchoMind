"""Offline checks of fictional scores and the published Demo 4 aggregate table."""

import csv
from pathlib import Path
import unittest


CSV = Path(__file__).resolve().parents[1] / "reports/demo4-hugagent-pilot-v2/contrasts.csv"


def scores(observed, predicted):
    a, b = observed
    x, y = predicted
    return b - a, y - x, (abs(x - a) + abs(y - b)) / 2, abs((y - x) - (b - a))


class Demo4Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with CSV.open(encoding="utf-8-sig", newline="") as stream:
            cls.rows = list(csv.DictReader(stream))

    def estimate(self, analysis, left, right, metric="gap_error", subset="all"):
        matches = [
            row for row in self.rows
            if (row["analysis"], row["left_arm"], row["right_arm"], row["metric"],
                row["weighting"], row["subset"], row["unit"]) ==
               (analysis, left, right, metric, "pair", subset, "tolerance_units")
        ]
        self.assertEqual(len(matches), 1, (analysis, left, right, metric, subset))
        return float(matches[0]["estimate"])

    def test_fictional_scenarios(self):
        for predicted, expected in [
            ((3, 3), (2, 0, 1, 2)),
            ((1, 3), (2, 2, 1, 0)),
            ((4, 2), (2, -2, 2, 4)),
            ((2, 4), (2, 2, 0, 0)),
        ]:
            with self.subTest(predicted=predicted):
                self.assertEqual(scores((2, 4), predicted), expected)

    def test_pooled_gap_change(self):
        # Counts from the published methods. All three estimates round to 0.001.
        for left, right in [("B", "A"), ("G", "ZeroGap")]:
            with self.subTest(contrast=(left, right)):
                tied = self.estimate("pilot", left, right, subset="tied")
                unequal = self.estimate("pilot", left, right, subset="unequal")
                total = self.estimate("pilot", left, right)
                self.assertAlmostEqual((539 * tied + 824 * unequal) / 1363, total,
                                       delta=0.001)

    def test_assignment_gain_identity(self):
        def change(metric):
            return self.estimate("exact_reassignment", "G", "B", metric)

        # Three estimates rounded independently to four decimal places.
        self.assertAlmostEqual(change("shuffled_gap_error") - change("assignment_gain"),
                               change("gap_error"), delta=0.000151)
