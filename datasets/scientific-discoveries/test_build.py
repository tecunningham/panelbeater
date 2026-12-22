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
            ("sci-near-earth-asteroids", 43697, 2826),
            ("sci-pulsars", 4502, 94),
            ("sci-mammals", 6904, 27),
            ("sci-amphibians", 2900, 165),
            ("sci-dinosaurs", 1796, 30),
            ("sci-fda-drugs", 1858, 60),
            ("sci-pdb-ligands", 50808, 3409),
            ("sci-molecules", 345, 8),
            ("sci-minerals", 2265, 31),
            ("sci-plants", 358058, 29),
            ("sci-fishes", 37804, 325),
            ("sci-ecod-folds", 2454, 0),
            ("sci-pdb-structures", 264843, 17624),
            ("sci-enzymes", 6972, 33),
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

    def test_original_names_and_publication_dates(self):
        from extract import original_id
        self.assertEqual(original_id(8, {8: 7, 7: 1}), 1)
        self.assertIsNone(original_id(8, {8: 7, 7: 8}))
        self.assertEqual(build.plant_year("(1988 publ. 1989)"), 1989)
        self.assertEqual(build.plant_year("(2008-2009 publ. 2013)"), 2013)
        self.assertEqual(build.plant_year("(2022 publ 2023)"), 2023)
        self.assertEqual(build.plant_year("(15 Sept. 1896)"), 1896)
        self.assertIsNone(build.plant_year("(1988–1989)"))
        self.assertIsNone(build.plant_year("(1806-1812)"))
        self.assertEqual(build.plant_year("(2018)"), 2018)
        self.assertEqual(build.plants()[2018], 2358)

    def test_historical_cutoffs(self):
        for slug, last, total, additions in [
            ("sci-natural-products", 2022, 36344, 1516),
            ("sci-protein-folds", 2022, 1467, 0),
            ("sci-spiders", 2025, 53614, 1137),
        ]:
            with self.subTest(slug=slug):
                points = self.points[slug]
                self.assertEqual(points[-1]["date"], f"{last}-12-31")
                self.assertEqual(int(points[-1]["value"]), total)
                self.assertEqual(total - int(points[-2]["value"]), additions)
                self.assertTrue(all(r["status"] == "confirmed" for r in points))
                self.assertGreaterEqual(len(points) - 1, 15)
        self.assertEqual(sum(build.products(2024).values()), 36422)
        self.assertEqual(max(build.folds()), 2014)

    def test_activity_numbers_are_counted_once(self):
        records = [
            {"ec_num": "1.1.1.1", "action": "created", "created_year": "1961"},
            {"ec_num": "1.1.1.1", "action": "created", "created_year": "1961"},
            {"ec_num": "1.1.1.2", "action": "deleted", "created_year": "1976"},
            {"ec_num": "1.1.1.3", "action": "transferred", "created_year": "1980"},
            {"ec_num": "7.1.1.9", "action": "created", "created_year": "1961"},
            {"ec_num": "1.1.1.4", "action": "created", "created_year": "2026"},
        ]
        self.assertEqual(build.enzyme_years(records, 2025), {1961: 2})
        self.assertEqual(build.enzyme_years(records, 2026), {1961: 2, 2026: 1})
        with self.assertRaises(ValueError):
            build.enzyme_years(records + [{"ec_num": "1.1.1.1", "action": "created", "created_year": "1963"}], 2026)

    def test_fish_synonyms_duplicates_and_conflicting_dates(self):
        record = {"species": "Tetrosomus reipublicae", "author": "Whitley 1930", "status": "Validation"}
        synonym = dict(record, species="Synonym", status="Synonym")
        self.assertEqual(build.fish_years([record, record, synonym]), {1930: 1})
        with self.assertRaises(ValueError):
            build.fish_years([record, dict(record, author="Other 1931")])
        with self.assertRaises(ValueError):
            build.fish_years([dict(record, author="Undated")])
        fish = self.points["sci-fishes"]
        self.assertEqual(fish[-1]["date"], "2026-11")
        self.assertEqual(int(fish[-2]["value"]) - int(fish[-3]["value"]), 405)

    def test_mineral_approvals_include_pending_papers(self):
        counts, pending = build.minerals()
        self.assertEqual(min(counts), 2000)
        self.assertEqual(counts[2021], 91)  # Includes Pomite, dated 02021 in RRUFF.
        self.assertEqual((counts[2025], pending[2025]), (88, 71))
        self.assertEqual(sum(pending.values()), 290)
        self.assertIn("part year: 31 so far, data through 2026-08-07", self.points["sci-minerals"][-1]["note"])
        self.assertIn("28 of 31", self.points["sci-minerals"][-1]["note"])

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
