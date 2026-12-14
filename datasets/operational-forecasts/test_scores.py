"""Run with python3 datasets/operational-forecasts/test_scores.py."""
import csv
import unittest
from statistics import mean

from build import GRIDS, ROOT, interval


class Scores(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "data.csv").open() as f:
            cls.rows = {(r["series"], r["month"]): r for r in csv.DictReader(f)}

    def test_matched_losses(self):
        for (series, month), row in self.rows.items():
            if series == "US7":
                continue
            baseline = float(row["baseline"])
            if baseline:
                self.assertAlmostEqual(float(row["ratio"]), float(row["raw"])/baseline, delta=1e-6)
            else:
                self.assertEqual(row["ratio"], "")
            if series in GRIDS:
                self.assertGreater(float(row["percent"]), 0)
            else:
                self.assertTrue(0 <= float(row["raw"]) <= 1)
            for year in ("2023", "2026"):
                if month < year or series not in ("ISNE", "M", "X"):
                    self.assertFalse(row[f"raw_{year}_trend"])

    def test_fixed_panel(self):
        months = {m for s, m in self.rows if s == "US7"}
        self.assertTrue(months)
        self.assertEqual(months, set.intersection(*({m for s, m in self.rows if s == g} for g in GRIDS)))
        for month in months:
            grids = [self.rows[g, month] for g in GRIDS]
            panel = self.rows["US7", month]
            self.assertEqual(int(panel["n"]), sum(int(r["n"]) for r in grids))
            for field in ("percent", "ratio", "raw", "baseline"):
                self.assertAlmostEqual(float(panel[field]), mean(float(r[field]) for r in grids), delta=1e-5)

    def test_no_lookahead(self):
        training = [(i, 1 + i % 12) for i in range(60)]
        result = interval(training + [(60, 1)], 60)
        self.assertIn(60, result)
        self.assertEqual(result, interval(training + [(60, 10000)], 60))
        self.assertEqual(interval(training[1:] + [(60, 1)], 60), {})


if __name__ == "__main__":
    unittest.main()
