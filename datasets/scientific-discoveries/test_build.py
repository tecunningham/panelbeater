"""Run with python3 -m unittest discover -s datasets/scientific-discoveries."""

import tempfile
import unittest
from pathlib import Path

import build


class DiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            build.build(Path(tmp))
            cls.points = {}
            for row in build.rows(Path(tmp) / "points.csv"):
                cls.points.setdefault(row["slug"], []).append(row)

    def test_published_molecule_checkpoints(self):
        # astromol/tests/baselines/production_data.json, figures_cumulative_detections_current
        counts = {int(r["date"][:4]): int(r["value"]) for r in self.points["sci-molecules"]}
        for year, total in [(2019, 214), (2020, 220), (2021, 259), (2024, 325), (2026, 345)]:
            self.assertEqual(counts[year], total)
        self.assertEqual(counts[2003], counts[2002])

    def test_catalogue_totals_and_partial_years(self):
        # Values from the pinned ledgers, including the dated subset of the JPL query.
        for slug, total, added in [
            ("sci-exoplanets", 6488, 399),
            ("sci-near-earth-asteroids", 43451, 2790),
            ("sci-mammals", 6904, 27),
            ("sci-amphibians", 2900, 165),
            ("sci-molecules", 345, 8),
        ]:
            with self.subTest(slug=slug):
                rows = self.points[slug]
                self.assertEqual(int(rows[-1]["value"]), total)
                self.assertEqual(total - int(rows[-2]["value"]), added)
                self.assertEqual(rows[-1]["status"], "provisional")
                self.assertTrue(all(r["status"] == "confirmed" for r in rows[:-1]))
                years = [int(r["date"][:4]) for r in rows]
                self.assertEqual(years, list(range(years[0], 2027)))
                self.assertLessEqual(years[0], 2010)
        self.assertEqual(self.points["sci-amphibians"][0]["value"], "0")
        self.assertEqual(self.points["sci-exoplanets"][0]["value"], "30")

    def test_release_snapshots_are_not_interpolated(self):
        actual = [(r["date"], int(r["value"])) for r in self.points["sci-reptiles"]]
        self.assertEqual(actual, build.reptiles())

    def test_missing_or_duplicate_year_in_annual_table(self):
        first = {"year": "2023", "count": "2"}
        for records in ([first], [first, first, {"year": "2024", "count": "1"}]):
            with self.assertRaises(ValueError):
                build.annual_counts(records, "year", "count", 2023, 2024)


if __name__ == "__main__":
    unittest.main()
