"""Check that publication gaps, source coverage and provisional counts stay distinct."""
import unittest

from build import SRC, ancient_dna, editions, treasure, volume


class HistoricalSeries(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.books = sorted(volume(path) for path in (SRC / "oxyrhynchus").glob("*.xml"))
        cls.years = {r[0]: r for r in editions(cls.books)}

    def test_numbered_entries(self):
        self.assertEqual(list(self.years), list(range(2000, 2027)))
        self.assertEqual(sum(r[1] for r in self.years.values()), 1159)
        self.assertEqual(self.years[2000][1], 0)
        self.assertEqual(self.years[2009][1], 89)
        self.assertIn("Vol. 74", self.years[2009][-1])

    def test_missing_volume_is_not_a_zero(self):
        with self.assertRaisesRegex(ValueError, "Discontinuous"):
            list(editions(self.books[:5] + self.books[6:]))

    def test_trailing_window(self):
        self.assertEqual(self.years[2003][2], "")
        self.assertEqual(self.years[2004][2], 32)
        self.assertEqual(self.years[2020][2], 54.8)
        self.assertEqual(self.years[2025][2], 30)
        self.assertEqual(self.years[2026][1:4], (22, "", "provisional"))

    def test_new_sections_only_where_documented(self):
        counts = {r[0]: r[4] for r in self.books[1:]}
        self.assertEqual(sum(bool(n) for n in counts.values()), 15)
        self.assertEqual(sum(n or 0 for n in counts.values()), 106)
        self.assertEqual(counts[81], 4)  # Only in the original BP summary.
        self.assertEqual(counts[82], 1)  # One item, no range.
        self.assertEqual(counts[89], "")

    def test_treasure_release(self):
        rows = list(treasure())
        self.assertEqual([r[0] for r in rows], list(range(2012, 2026)))
        self.assertEqual([r[1] for r in rows[:5]], [990, 990, 1011, 1005, 1116])
        self.assertEqual([r[1] for r in rows[-3:]], [1343, 1537, 1779])
        self.assertEqual(rows[-2][5], 1476)
        self.assertEqual(rows[-1][-1], "provisional")
        self.assertTrue(all(r[-1] == "reported" for r in rows[:-1]))
        for r in rows:
            self.assertEqual(sum(r[2:5]), r[1])

    def test_ancient_dna_release(self):
        rows = list(ancient_dna())
        self.assertEqual([r[0] for r in rows], list(range(2010, 2027)))
        self.assertEqual(rows[-1][2], 17624)
        self.assertEqual(rows[-2][1], 3836)
        self.assertEqual(rows[-1][1], 60)
        self.assertEqual(rows[-1][-1], "provisional")
        self.assertTrue(all(r[-1] == "published" for r in rows[:-1]))


if __name__ == "__main__":
    unittest.main()
