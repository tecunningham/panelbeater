"""The primary frontier includes internal runs. The sensitivity fit is released-only."""
import unittest

import build


class PredictionFrontierTests(unittest.TestCase):
    def test_internal_records(self):
        panels = {s["slug"]: build.analyse(s) for s in build.load_perplexity()}
        for slug, last in [("ppl-anthropic-code", 0.225), ("ppl-openai-code", 0.732)]:
            panel = panels[slug]
            self.assertEqual(panel["points"][-1]["frontier"], last)
            for p in panel["points"]:
                self.assertEqual(p["frontier"], min(x["y"] for x in panel["points"] if x["date"] <= p["date"]))
        anth = panels["ppl-anthropic-code"]
        self.assertEqual([p["y"] for p in anth["points"] if p["record"] and not p["released"]],
                         [0.238, 0.231, 0.225])
        self.assertEqual(anth["n_records_post"], 4)
        self.assertAlmostEqual(anth["chg_2026"], 100 * (0.225 / 0.264 - 1))

    def test_secondary_fit_and_preperiod(self):
        for s in build.load_perplexity():
            if not any(not p["released"] for p in s["points"]):
                continue
            primary = build.analyse(s)
            public = build.analyse(dict(s, points=[p for p in s["points"] if p["released"]]))
            self.assertEqual(primary["accel_all"], public["accel_all"])
            self.assertEqual(primary["grid"], public["grid"])
            for field in ("accel", "dev", "slope_2026"):
                self.assertNotEqual(primary[field], public[field])
