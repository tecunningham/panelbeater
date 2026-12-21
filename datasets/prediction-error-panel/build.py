"""Prediction-error panel: supervised-learning errors on fixed held-out test sets.

Each series is one fixed test set and one metric; each point is a model scored on it, dated by the
reported model date. The frontier tracks the lowest reported error, including internal models.

Inputs (offline, already in this repository):
  ../perplexity-metrics/data.csv, anthropic_loss.csv, open_weight_bpb.csv
  sources/tabarena_leaderboard_full.csv   TabArena-v0.1 pinned leaderboard (autogluon/tabarena)
  sources/tabarena_method_dates.csv       date each method was introduced, from TabArena's metadata
  ../forecast-skill/series_meta.csv, points.csv   the retrospective medical (med-*) series
Outputs: series.csv (one row per series), points.csv (one row per series x model),
         trend.csv (monthly grid of the fitted pre-2026 trend and its 2026 prediction band).

To add a series, append a dict to the list returned by a loader (or write a new loader for a new
kind, add it to LOADERS and its label to KINDS). Everything downstream is shared.

Inclusion rule, applied identically to every series:
  held out       the test data were not available to train the models scored on it
  fixed test     every model in the series is scored on the same data, in the same unit
  measured       the error is computed directly, not estimated from a proxy
  >= 4 record-setting models before 2026, spanning >= 2 years
  a model dated in 2026

Trend test: the measure is fitted on reported model date by least squares over the record-setting
models before 2026. Each series names its transform: "linear" for a loss that is already a log
(perplexity: loss per token or byte), "log" for an error where a constant percentage cut per year is
the natural steady state. dev = mean residual of the 2026 record-setting models against the
extrapolation, in % of the pre-2026 level. The 95% interval is the least-squares prediction interval
for that mean (Student t, n - 2 degrees of freedom), which treats residuals as independent;
record-setting points are selected, so read it as indicative.

Acceleration = change in the frontier from 1 Jan 2026 to AS_OF, per year, divided by the pre-2026
slope ("years of pre-2026 progress per year"). A ratio of slopes is unchanged by any shift or
rescaling of the measure, so for a linear-transform series it does not depend on the unknown floor
(the entropy of the test text). accel_all is the same ratio fitted to every released model, for
series where the scored models are one lab's successive flagships (all_models_fit).
"""
import argparse
import csv
import math
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PPL = ROOT.parent / "perplexity-metrics"
CUT = 2026.0
AS_OF = "2026-12-16"  # the 2026 rate is measured from 1 Jan 2026 to this date
GRID_END = 2027.0
MIN_PRE_RECORDS = 4
MIN_PRE_YEARS = 2.0
REPO = "https://github.com/tecunningham/panelbeater/tree/main/datasets/"

KINDS = {
    "perplexity": "Language-model perplexity (next-token prediction loss)",
    "tabular": "Tabular prediction (classification and regression on tables)",
    "clinical": "Clinical risk prediction (patient outcomes from health records)",
}
FSK = ROOT.parent / "forecast-skill"
SRC = ROOT / "sources"

# Two-sided 95% Student t critical values by degrees of freedom.
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262,
        10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110,
        18: 2.101, 19: 2.093, 20: 2.086, 25: 2.060, 30: 2.042}


def t975(df):
    if df in T975:
        return T975[df]
    return T975[max(k for k in T975 if k <= df)] if df < 30 else 1.96 + 2.4 / df


def year_frac(iso):
    d = date.fromisoformat(iso)
    start = date(d.year, 1, 1)
    return d.year + (d - start).days / (date(d.year + 1, 1, 1) - start).days


def rows(name):
    with open(PPL / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pt(r, y, released=True):
    return {"date": r["date"], "model": r["model"], "lab": r["lab"], "y": float(y), "released": released}


def load_perplexity():
    data = rows("data.csv")
    anth = rows("anthropic_loss.csv")
    bpb = rows("open_weight_bpb.csv")
    ppl_src = REPO + "perplexity-metrics"
    # A loss per token is already a log (of perplexity), so its trend is fitted in levels; the ratio
    # of two slopes is then unaffected by the unknown entropy floor of the test text.
    common = dict(kind="perplexity", transform="linear", source_url=ppl_src)
    return [
        dict(common, slug="ppl-openai-code",
             title="Base-model loss on OpenAI's internal codebase",
             short="OpenAI code loss",
             about="Next-token prediction loss of OpenAI base models (before post-training) on a fixed snapshot of OpenAI's private codebase; two Microsoft AI (MAI) base models were scored on the same set",
             test_set="Fixed snapshot of OpenAI's internal codebase, OpenAI tokenizer",
             metric="Log-perplexity (nats per token)", scored="OpenAI and Microsoft AI base models, reported by the labs",
             held_out=True, fixed=True, measured=True, all_models_fit=True,
             note="Self-reported by the lab. Model dates are mid-month approximations. The frontier includes internal models.",
             upstream_url="https://openai.com/index/perplexity-and-intelligence/",
             points=[pt(r, r["log_perplexity"], r["is_internal"] != "true")
                     for r in data if r["measurement_type"] == "direct_openai_eval"]),
        dict(common, slug="ppl-anthropic-code",
             title="Base-model loss on Anthropic's internal codebase",
             short="Anthropic code loss",
             about="Next-token prediction loss of Claude base models (before post-training) on Anthropic's own private codebase; a different test set and tokenizer from OpenAI's, so levels are not comparable between the two",
             test_set="Anthropic's internal codebase, Anthropic tokenizer",
             metric="Pretraining loss (per token)", scored="Claude base models, reported by Anthropic",
             held_out=True, fixed=True, measured=True, all_models_fit=True,
             note="Self-reported by the lab. Model dates are mid-month approximations. The frontier includes internal models.",
             upstream_url="https://www.anthropic.com/research/measuring-capabilities-pacing-frontier",
             points=[pt(r, r["pretraining_loss"], r["is_internal"] != "true") for r in anth]),
        dict(common, slug="ppl-uncheatable-all",
             title="Open-weight base models on UncheatableEval, all sizes up to 36B",
             short="Open-weight bits per byte · up to 36B",
             about="Bits per byte (BPB: bits needed per byte of text, so it does not depend on the tokenizer) of open-weight base models on text first published in October 2026, averaged over 15 domains; models up to 36 billion parameters",
             test_set="UncheatableEval 2026-10: 15 domains (arXiv, GitHub, news, Wikipedia, fiction) published October 2026",
             metric="Bits per byte", scored="48 open-weight base models, 1B to 36B parameters, scored by UncheatableEval",
             held_out=True, fixed=True, measured=True,
             note="All models were scored in late 2026 on the same texts, so older models are also further in time from the test texts. Two models released after October 2026 could have seen them; neither sets a record. The frontier here mixes better training with larger models.",
             upstream_url="https://huggingface.co/spaces/Jellyfish042/UncheatableEval",
             points=[pt(r, r["bpb_all"]) for r in bpb]),
        dict(common, slug="ppl-uncheatable-7b9b",
             title="Open-weight base models on UncheatableEval, 7B to 9B parameters",
             short="Open-weight bits per byte · 7B–9B",
             about="Bits per byte (BPB: bits needed per byte of text, so it does not depend on the tokenizer) of open-weight base models of 7 to 9 billion parameters on text first published in October 2026; holding size fixed isolates gains from data and training methods",
             test_set="UncheatableEval 2026-10: 15 domains (arXiv, GitHub, news, Wikipedia, fiction) published October 2026",
             metric="Bits per byte", scored="Open-weight base models of 7B to 9B parameters, scored by UncheatableEval",
             held_out=True, fixed=True, measured=True,
             note="All models were scored in late 2026 on the same texts, so older models are also further in time from the test texts. One model released after October 2026 could have seen them; it does not set a record.",
             upstream_url="https://huggingface.co/spaces/Jellyfish042/UncheatableEval",
             points=[pt(r, r["bpb_all"]) for r in bpb if r["size_tier"] == "7B–9B"]),
        dict(common, slug="ppl-anpi-proxy",
             title="ANPI behavioural proxy for loss on OpenAI's code eval, served models of five labs",
             short="ANPI proxy · cross-lab",
             about="Anpaure's Pretraining Index (ANPI): an estimate of what served chat models from Anthropic, Google, Meta and xAI would score on OpenAI's code evaluation, inferred from their behaviour",
             test_set="OpenAI's code evaluation (estimated, not run)",
             metric="Estimated log-perplexity (nats per token)", scored="Served models from Anthropic, Google DeepMind, Meta AI and xAI, estimated by a third party",
             held_out=True, fixed=True, measured=False,
             note="Each estimate has a 95% interval of about ±0.03.",
             upstream_url="https://anpaure.github.io/pretraining-index/",
             points=[pt(r, r["log_perplexity"]) for r in data if r["measurement_type"] == "anpi_proxy"]),
        dict(common, slug="ppl-tu-open-weight",
             title="Tu estimates for open-weight models on OpenAI's code eval",
             short="Tu estimates · open-weight",
             about="Xinming Tu's estimates of what large open-weight models would score on OpenAI's code evaluation, bridged from public code",
             test_set="OpenAI's code evaluation (estimated, not run)",
             metric="Estimated log-perplexity (nats per token)", scored="Large open-weight models, estimated by a third party",
             held_out=True, fixed=True, measured=False,
             note="Each estimate is about ±0.025.",
             upstream_url="https://github.com/XinmingTu/perplexity-bridge",
             points=[pt(r, r["log_perplexity"]) for r in data if r["measurement_type"] == "tu_open_weight"]),
    ]


def pad_date(d):
    """TabArena gives 'YYYY', 'YYYY-MM' or 'YYYY-MM-DD'; a bare year is placed mid-year, a month mid-month."""
    return d + "-07-01" if len(d) == 4 else d + "-15" if len(d) == 7 else d


def load_tabular():
    with open(SRC / "tabarena_method_dates.csv", newline="", encoding="utf-8") as f:
        dates = {r["ta_name"]: r for r in csv.DictReader(f)}
    with open(SRC / "tabarena_leaderboard_full.csv", newline="", encoding="utf-8") as f:
        board = list(csv.DictReader(f))
    since = "2014-01-01"  # the gradient-boosting era; k-nearest neighbours (1951) to extra trees (2006) are left out

    def points(keep):
        best = {}
        for r in board:
            d = dates[r["ta_name"]]
            if not d["date_introduced"] or pad_date(d["date_introduced"]) < since or not keep(r):
                continue
            elo = float(r["elo"])
            # Elo is fitted so that a default random forest is 1000 and 400 points are 10x odds, so this
            # is the odds of losing a head-to-head on a dataset split against that fixed reference. Its
            # log is linear in Elo. Improvability is not used: it is the gap to the best method in the
            # pool, so it falls towards zero for the newest leader by construction.
            p = {"date": pad_date(d["date_introduced"]), "model": f"{r['method']} · Elo {elo:.0f}",
                 "lab": d["organization"] or "—", "y": 10 ** ((1000 - elo) / 400), "released": True}
            if r["ta_name"] not in best or p["y"] < best[r["ta_name"]]["y"]:
                best[r["ta_name"]] = p
        return list(best.values())

    common = dict(
        kind="tabular", transform="log", held_out=True, fixed=True, measured=True,
        source_url=REPO + "prediction-error-panel",
        upstream_url="https://github.com/autogluon/tabarena",
        test_set="TabArena-v0.1: 51 curated tabular datasets (classification and regression), 816 train/test splits. The measure is TabArena's Elo rating (default random forest = 1000; 400 points = a factor of 10 in odds) restated as odds of losing a head-to-head against that default random forest",
        metric="Odds of losing to a default random forest")
    caveat = ("Elo is fitted from pairwise wins among the 75 methods on the leaderboard pinned on 15 December 2026, so values shift a little when a method is added. "
              "The datasets are public, so models pretrained on real tables may have seen them (TabArena documents one such case, the first LimiX-2 checkpoint, which is not on this leaderboard). "
              "Dates are TabArena's date_introduced for each method (paper or release), mid-month or mid-year where only a month or year is given. "
              "Only methods introduced since 2014 are shown; Xiaomi-TabLDM has no date upstream and is left out.")
    return [
        dict(common, slug="tab-tabarena-all",
             title="TabArena-v0.1 Elo, best configuration of every model and system",
             short="TabArena · all entrants",
             about="TabArena is a living benchmark of machine-learning methods on 51 tables. Each point is a method at the date it was introduced, with its best listed setting (default, tuned, or tuned and ensembled); it includes multi-model systems such as AutoGluon (an AutoML package) and TabPFN-Thinking",
             scored="74 dated methods: tree ensembles, neural networks, tabular foundation models and AutoML systems, scored by the TabArena maintainers",
             note=caveat + " Some systems run behind a closed API (Chakra-Tab).",
             points=points(lambda r: True)),
        dict(common, slug="tab-tabarena-default",
             title="TabArena-v0.1 Elo, single models at default settings",
             short="TabArena · single models, default",
             about="The same benchmark restricted to single models run once at their default settings, with no tuning, ensembling or multi-model systems; this is the cleanest comparison of the models themselves",
             scored="Single models at default settings (no AutoML systems), scored by the TabArena maintainers",
             note=caveat,
             points=points(lambda r: r["method_type"] == "config")),
    ]


# Plain-language line per clinical group (acronyms spelled out), keyed on forecast-skill's `group`.
CLINICAL_ABOUT = {
    "ehrshot": "EHRSHOT: a public benchmark for predicting clinical outcomes from electronic health records (EHR), with a fixed test split",
    "mimic3-ihm": "MIMIC-III: a public database of intensive care unit (ICU) stays; the benchmark task is predicting in-hospital death from the first 48 hours",
    "physionet2012": "PhysioNet 2012 challenge: predicting in-hospital death from the first 48 hours of an intensive care unit (ICU) stay",
    "cvd-10y": "Successive published risk equations for a first heart attack or stroke within 10 years, each applied to the same patients after their outcomes were known",
    "cardiac-surgery": "Successive published risk scores for death after heart surgery (EuroSCORE, and the Society of Thoracic Surgeons (STS) score), each applied to the same patients",
    "icu-severity": "Successive published intensive care unit (ICU) severity scores (APACHE, SAPS, MPM) for death in hospital, each applied to the same patients",
    "sepsis-mortality": "Successive published sepsis criteria (SIRS, SOFA, qSOFA) as predictors of death in hospital, each applied to the same patients",
}


def load_clinical():
    """Retrospective medical series held in ../forecast-skill: a fixed cohort or test split, scored by
    successive methods. They were on the Forecast Error tab until 2026-12-17; nothing in them was
    issued before the outcome was known, so they are prediction error."""
    pts, urls = {}, {}
    with open(FSK / "points.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if not r["slug"].startswith("med-") or r["fitted"] != "true":
                continue
            t = float(r["t"])
            y0 = int(t)
            # forecast-skill dates by year (placed mid-year) or by a year fraction.
            d = date(y0, 7, 1) if t == y0 else date.fromordinal(
                date(y0, 1, 1).toordinal() + round((t - y0) * (date(y0 + 1, 1, 1) - date(y0, 1, 1)).days))
            pts.setdefault(r["slug"], []).append(
                {"date": d.isoformat(), "model": r["label"] or "—", "lab": "—", "y": float(r["y"]), "released": True})
            urls.setdefault(r["slug"], set()).add(r["url"])
    out = []
    with open(FSK / "series_meta.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["slug"] not in pts:
                continue
            direct = urls[r["slug"]] - {""}
            fixed = "splits are not identical" not in r["forecaster_note"]
            out.append(dict(
                kind="clinical", transform="log", slug="clin-" + r["slug"][4:], title=r["title"], short=r["short"],
                about=CLINICAL_ABOUT[r["group"]], test_set=r["subtitle"].rstrip("."), metric=r["unit"],
                scored="Published methods or risk scores, each dated by the year it was published",
                held_out=True, fixed=fixed, measured=True,
                note=r["forecaster_note"] + " Dates are publication years, so several methods can share a date.",
                source_url=REPO + "forecast-skill",
                upstream_url=direct.pop() if len(direct) == 1 else r["upstream_url"],
                points=pts[r["slug"]]))
    return out


LOADERS = [load_perplexity, load_tabular, load_clinical]


def ols(xs, ys):
    n = len(xs)
    xb, yb = sum(xs) / n, sum(ys) / n
    sxx = sum((x - xb) ** 2 for x in xs)
    b = sum((x - xb) * (y - yb) for x, y in zip(xs, ys)) / sxx
    return yb - b * xb, b, xb, sxx


def analyse(s):
    pts = sorted(s["points"], key=lambda p: (p["date"], p["y"]))
    best = math.inf
    for p in pts:
        p["t"] = year_frac(p["date"])
        # Lowest score first within a date. Release status only affects the
        # secondary released-model fit, never eligibility for the frontier.
        p["record"] = p["y"] < best
        if p["record"]:
            best = p["y"]
        p["frontier"] = best if best < math.inf else None
    rec = [p for p in pts if p["record"]]
    pre = [p for p in rec if p["t"] < CUT]
    post = [p for p in rec if p["t"] >= CUT]
    any_post = any(p["t"] >= CUT for p in pts)
    pre_years = (CUT - pre[0]["t"]) if pre else 0.0
    fails = []
    if not s["held_out"]:
        fails.append("test data not held out")
    if not s["fixed"]:
        fails.append("test set or unit changes within the series")
    if not s["measured"]:
        fails.append("estimated from a proxy, not measured")
    if pre and len(pre) < MIN_PRE_RECORDS:
        fails.append(f"only {len(pre)} record-setting model{'s' if len(pre) != 1 else ''} before 2026 (needs {MIN_PRE_RECORDS})")
    if pre_years < MIN_PRE_YEARS:
        fails.append(f"only {pre_years:.1f} years before 2026 (needs {MIN_PRE_YEARS:.0f})" if pre else "no data before 2026")
    if not any_post:
        fails.append("no model dated in 2026")
    base = math.exp(sum(math.log(p["y"]) for p in pre) / len(pre)) if pre else math.exp(
        sum(math.log(p["y"]) for p in rec) / len(rec))
    for p in pts:
        p["rel"] = p["y"] / base
    out = dict(s, points=pts, base=base, n_models=len(pts), n_records_pre=len(pre), n_records_post=len(post),
               pre_years=pre_years, first=pts[0]["date"][:7], last=pts[-1]["date"][:7],
               included=not fails, fails="; ".join(fails), slope=None, dev=None, lo=None, hi=None,
               chg_2026=None, slope_2026=None, accel=None, accel_all=None, grid=[])
    if pre and post:
        out["chg_2026"] = 100 * (post[-1]["y"] / pre[-1]["y"] - 1)
    if len(pre) >= MIN_PRE_RECORDS:
        log = s["transform"] == "log"
        g = math.log if log else (lambda v: v)
        inv = math.exp if log else (lambda v: v)
        pct = (lambda v: 100 * (math.exp(v) - 1)) if log else (lambda v: 100 * v)
        n = len(pre)
        xs = [p["t"] - CUT for p in pre]
        a, b, xb, sxx = ols(xs, [g(p["rel"]) for p in pre])
        s2 = sum((g(p["rel"]) - a - b * x) ** 2 for p, x in zip(pre, xs)) / (n - 2)
        tc = t975(n - 2)
        out["slope"] = pct(b)
        if post:
            m = len(post)
            xm = sum(p["t"] - CUT for p in post) / m
            d = sum(g(p["rel"]) - a - b * (p["t"] - CUT) for p in post) / m
            se = math.sqrt(s2 * (1 / m + 1 / n + (xm - xb) ** 2 / sxx))
            out["dev"], out["lo"], out["hi"] = (pct(v) for v in (d, d - tc * se, d + tc * se))
            # Acceleration: change in the frontier from 1 Jan 2026 to AS_OF, per year, over the pre-2026
            # slope. End points rather than a fit, because the frontier is a step function and a fit to
            # a few records early in the year would ignore the months with no new record.
            b_post = (g(post[-1]["rel"]) - g(pre[-1]["rel"])) / (year_frac(AS_OF) - CUT)
            out["slope_2026"] = pct(b_post)
            if b < 0:
                out["accel"] = b_post / b
        # Sensitivity: the same ratio fitted to every released model, not only record-setters.
        rel_pre = [p for p in pts if p["released"] and p["t"] < CUT]
        rel_post = [p for p in pts if p["released"] and p["t"] >= CUT]
        if s.get("all_models_fit") and len(rel_pre) >= 3 and len(rel_post) >= 3:
            b0 = ols([p["t"] for p in rel_pre], [g(p["rel"]) for p in rel_pre])[1]
            b1 = ols([p["t"] for p in rel_post], [g(p["rel"]) for p in rel_post])[1]
            if b0 < 0:
                out["accel_all"] = b1 / b0
        k = round((GRID_END - pre[0]["t"]) * 12)
        for i in range(k + 1):
            t = GRID_END - (k - i) / 12
            x = t - CUT
            mu = a + b * x
            row = {"t": t, "trend": inv(mu), "low": None, "high": None}
            if t >= CUT - 1e-9:
                se = math.sqrt(s2 * (1 + 1 / n + (x - xb) ** 2 / sxx))
                row["low"], row["high"] = inv(mu - tc * se), inv(mu + tc * se)
            out["grid"].append(row)
    return out


def f(v, nd=2):
    return "" if v is None else f"{v:.{nd}f}"


def build():
    series = [analyse(s) for load in LOADERS for s in load()]
    s_cols = ["slug", "kind", "kind_label", "title", "short", "about", "test_set", "metric", "scored",
              "held_out", "fixed", "measured", "first", "last", "n_models", "n_records_pre", "n_records_post",
              "pre_years", "included", "fails", "note", "base", "slope_pct_yr", "dev_pct", "dev_lo_pct",
              "dev_hi_pct", "chg_2026_pct", "transform", "slope_2026_pct_yr", "accel", "accel_all", "source_url", "upstream_url"]
    s_rows = [[s["slug"], s["kind"], KINDS[s["kind"]], s["title"], s["short"], s["about"], s["test_set"],
               s["metric"], s["scored"], s["held_out"], s["fixed"], s["measured"], s["first"], s["last"],
               s["n_models"], s["n_records_pre"], s["n_records_post"], f(s["pre_years"], 1), s["included"],
               s["fails"], s["note"], f(s["base"], 5), f(s["slope"]), f(s["dev"], 1), f(s["lo"], 1), f(s["hi"], 1),
               f(s["chg_2026"], 1), s["transform"], f(s["slope_2026"]), f(s["accel"], 1), f(s["accel_all"], 1), s["source_url"], s["upstream_url"]] for s in series]
    p_cols = ["slug", "date", "t", "model", "lab", "y", "rel", "frontier_rel", "record", "released"]
    p_rows = [[s["slug"], p["date"], f(p["t"], 4), p["model"], p["lab"], f(p["y"], 5), f(p["rel"], 5),
               "" if p["frontier"] is None else f(p["frontier"] / s["base"], 5), p["record"], p["released"]]
              for s in series for p in s["points"]]
    t_cols = ["slug", "t", "trend_rel", "low_rel", "high_rel"]
    t_rows = [[s["slug"], f(g["t"], 4), f(g["trend"], 5), f(g["low"], 5), f(g["high"], 5)]
              for s in series for g in s["grid"]]
    return {"series.csv": (s_cols, s_rows), "points.csv": (p_cols, p_rows), "trend.csv": (t_cols, t_rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if the CSVs on disk differ from a rebuild")
    ap.add_argument("--out-dir", type=Path, default=ROOT, help="write the CSVs here (used by scripts/audit.py)")
    args = ap.parse_args()
    import io
    stale = []
    for name, (cols, body) in build().items():
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(cols)
        w.writerows(body)
        path = args.out_dir / name
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != buf.getvalue():
                stale.append(name)
        else:
            path.write_text(buf.getvalue(), encoding="utf-8")
            print(f"wrote {name}: {len(body)} rows")
    if stale:
        raise SystemExit("stale: " + ", ".join(stale))


if __name__ == "__main__":
    main()
