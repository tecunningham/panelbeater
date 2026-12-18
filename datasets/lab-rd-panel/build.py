"""Lab R&D panel: what AI labs have published about AI's effect on their own research and engineering.

One row per panel (a chart on the Curve-Bending "Lab R&D" tab), per series and per observation.
Every observation also carries the lab's own public frontier score on two capability indices at
that date, so each chart can be drawn against capability instead of time:
  eci   Epoch Capabilities Index (Epoch AI)
  aeci  Anthropic's version of the same index (Anthropic and OpenAI models only)
The frontier is the highest score among that lab's publicly released models on or before the
observation date (internal models are ahead of it, by an unpublished margin). Series dated to the
month only are matched at month end, so a model released late in its month is counted.

Inputs (offline):
  sources/openai_jagged_frontier.json   OpenAI, Research acceleration: The jagged frontier (18 Nov 2026)
  sources/anthropic_rsi.json            Anthropic Institute, When AI builds itself (charts read off images)
  sources/anthropic_employment.json     Anthropic, How employment is changing at Anthropic, Figure 3
  sources/anthropic_agent_hours.json    the same report, Figure 2 (agent hours per human work-hour)
  sources/openai_agent_use.json         OpenAI, the same report as above: agent workdays and concurrency
  sources/gemini_4_argon.json           Google DeepMind, Gemini 4 Argon Safety & Security Report, Fig. 3.15
  ../lab-rd-metrics/uplift.csv          Anthropic staff self-reported uplift (METR's figure)
  ../metr-time-horizon/horizons.csv     OpenAI delegated-task 50% horizon (fitted by METR)
  ../perplexity-metrics/*.csv           OpenAI and Anthropic pretraining loss
  ../capability-indices/data.csv        ECI and AECI scores by model
Outputs: panels.csv, series.csv, points.csv.

Nothing is interpolated or invented. Where a measure has no published series (pull requests per
engineer), the panel records that in `missing`. Values derived here rather than published are
flagged `derived`; values read off a chart image are flagged `estimate`.
"""
import argparse
import calendar
import csv
import io
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "sources"
DS = ROOT.parent

OAI = "https://openai.com/index/research-acceleration-jagged-frontier/"
ANT_RSI = "https://www.anthropic.com/institute/recursive-self-improvement"
ANT_EMP = "https://www.anthropic.com/research/employment-at-anthropic"
GDM = "https://storage.googleapis.com/deepmind-media/gemini/gemini_4_safety_report.pdf"
METR_ANT = "https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/"
METR_Q4 = "https://metr.org/blog/2026-11-20-q4-2026-capability-update/"
OAI_PPL = "https://openai.com/index/perplexity-and-intelligence/"
ANT_PPL = "https://www.anthropic.com/research/measuring-capabilities-pacing-frontier"

N_OAI = "OpenAI, Research acceleration: The jagged frontier (Nov 2026)"
N_RSI = "Anthropic Institute, When AI builds itself (2026)"
N_EMP = "Anthropic, How employment is changing at Anthropic (Oct 2026)"
N_GDM = "Google DeepMind, Gemini 4 Argon Safety & Security Report (Oct 2026)"
N_METR_ANT = "METR, Independent assessment of AI R&D acceleration at Anthropic (Nov 2026)"
N_METR_Q4 = "METR, Q4 2026 capability update (horizon fitted to OpenAI's data)"

# id, title, plain-language subtitle, y label, scale, reversed, missing. The pretraining-loss panel is
# drawn as one chart per lab (split = "lab") because the labs use different test sets.
# A reference value the y axis always includes, drawn as a labelled line: (value, label).
BASELINES = {"uplift": (1, "1× = no gain from AI"), "agent-hours": (1, "1 = agents work as long as people")}

PANELS = [
    ("code", "Code output per engineer",
     "Lines of code changed or merged per active contributor, and code commits per engineer, each as a multiple of that series' own baseline period.",
     "Multiple of baseline", "log", False,
     "Pull requests per engineer: no lab has published a count over time. Google DeepMind reports pull requests only as shares by how much of the code AI wrote (see “Share of work done by AI”). Commits: Anthropic only."),
    ("uplift", "Self-reported productivity",
     "Staff answers to “how much more do you get done with AI than without”, as a multiplier (2× = twice the output).",
     "Self-reported multiplier (×)", "log", False,
     "OpenAI has published one survey, not a series. Google DeepMind has published none."),
    ("experiments", "Experiments run",
     "Logged research experiments per active experimenter, as a multiple of the 2025 average.",
     "Multiple of 2025 average", "linear", False,
     "OpenAI only; Anthropic and Google DeepMind have not published experiment counts."),
    ("spend", "Spending on agents per researcher",
     "What each researcher's use of AI agents would cost per day at API (application programming interface) list prices, in US dollars.",
     "US$ per researcher per day", "log", False,
     "OpenAI only. Anthropic's filings give total R&D compute, not agent use by staff (see the Labs dashboard)."),
    ("spend-ratio", "Spending on agents relative to researcher pay",
     "Agent use valued at API list prices, divided by researchers' cash pay and benefits (equity, 70 to 80% of target pay, is excluded).",
     "Agent spend ÷ non-equity pay", "linear", False,
     "OpenAI only."),
    ("agent-hours", "Agent working time relative to human working time",
     "How long AI agents run for each hour, or each day, that staff work. Above 1, agents put in more working time than the people directing them. The two labs count differently, so compare shapes, not levels.",
     "Agent time per unit of human time", "log", False,
     "Google DeepMind has not published agent running time."),
    ("concurrency", "Concurrent agents per researcher",
     "Share of researchers whose busiest moment of a typical day has at least 4, 8 or 16 AI agents working for them at once (subagents and parallel sessions included).",
     "% of researchers with recorded activity", "linear", False,
     "OpenAI only."),
    ("horizon", "Time horizon of delegated tasks",
     "Length of task, in human working time, that agents complete without help half the time (the “50% time horizon”), on tasks researchers chose to hand over.",
     "50% time horizon (minutes)", "log", False,
     "OpenAI only. Google DeepMind published success by task size for one sample, not over time."),
    ("automation", "Share of work done by AI",
     "Share of delegated tasks or coding sessions the agent finished with no human correction, and share of code or pull requests (proposed code changes) written by AI. Each lab defines its measure differently.",
     "% of tasks, sessions or pull requests", "linear", False, ""),
    ("perplexity", "Pretraining loss (perplexity), inverted",
     "How badly each lab's base models predict the next token on that lab's own fixed test text (log-perplexity; lower is better). Axis is flipped so up is better. The two labs use different test sets, so each has its own axis.",
     "Loss per token (axis reversed)", "log", True,
     "Google DeepMind has not published its pretraining loss."),
]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_json(name):
    return json.loads((SRC / name).read_text(encoding="utf-8"))


def month_end(iso):
    d = date.fromisoformat(iso)
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1]).isoformat()


def frontiers():
    """{(index, lab): [(date, running max score, model)]} over publicly released models."""
    out = {}
    for r in read_csv(DS / "capability-indices" / "data.csv"):
        if r["index"] in ("ECI", "AECI") and r["is_internal"] == "false":
            out.setdefault((r["index"], r["lab"]), []).append((r["date"], float(r["score"]), r["model"]))
    for key, rows in out.items():
        rows.sort()
        best, steps = None, []
        for d, s, m in rows:
            if best is None or s > best:
                best = s
                steps.append((d, s, m))
        out[key] = steps
    return out


def frontier_at(fr, index, lab, iso):
    hit = None
    for d, s, m in fr.get((index, lab), []):
        if d <= iso:
            hit = (s, m)
    return hit


def S(slug, panel, lab, label, kind, unit, source_name, upstream_url, *, estimate=False, derived=False,
      caveat="", note="", asof="day", points=()):
    return dict(slug=slug, panel=panel, lab=lab, label=label, kind=kind, unit=unit, source_name=source_name,
                upstream_url=upstream_url, estimate=estimate, derived=derived, caveat=caveat, note=note,
                asof=asof, points=list(points))


def P(d, v, lo=None, hi=None, label="", estimate=False):
    return dict(date=d, value=v, lo=lo, hi=hi, label=label, estimate=estimate)


def quarter_mid(q):
    y, k = int(q[:4]), int(q[5])
    return date(y, 3 * k - 1, 15).isoformat()


def build_series():
    oai = load_json("openai_jagged_frontier.json")
    rsi = load_json("anthropic_rsi.json")
    emp = load_json("anthropic_employment.json")
    gdm = load_json("gemini_4_argon.json")
    use = load_json("openai_agent_use.json")
    hrs = load_json("anthropic_agent_hours.json")
    out = []

    # --- code output
    out.append(S("openai-loc", "code", "OpenAI", "OpenAI: lines of code changed per active contributor", "lines",
                 "multiple of pre-2025 average", N_OAI, OAI + "#lines-of-code-changed",
                 note="Trailing 28-day average, kept here at every seventh day. Tests excluded.",
                 points=[P(d, v) for d, v in oai["lines_of_code"]["values"]]))
    out.append(S("anthropic-loc", "code", "Anthropic", "Anthropic: lines of code merged per active contributor", "lines",
                 "multiple of pre-2025 average", N_RSI, ANT_RSI, estimate=True,
                 note="Quarterly averages, dated mid-quarter. 2025 Q1 onward are the printed labels; earlier quarters are read off the chart image. 2026 Q2 is a partial quarter.",
                 points=[P(quarter_mid(r["quarter"]), r["value"], label=r["quarter"] + (" (partial)" if r["partial"] else ""),
                           estimate=r["printed_label"] is None) for r in rsi["lines_of_code"]["values"]]))
    out.append(S("anthropic-commits", "code", "Anthropic", "Anthropic: code commits per engineer", "commits",
                 "multiple of December 2025 level", N_EMP, ANT_EMP, estimate=True,
                 caveat="Different baseline from the lines-of-code series (December 2025 = 1×, not the pre-2025 average), and a smoothed line read off a chart image.",
                 note="Loess smoother of the underlying index, read at the first of each month.",
                 points=[P(d, v, estimate=e) for d, v, e in emp["commits_per_engineer"]["values"]]))

    # --- self-reported productivity
    up = [r for r in read_csv(DS / "lab-rd-metrics" / "uplift.csv") if r["lab"] == "Anthropic"]
    for name, slug in [("Broad Slack poll", "anthropic-uplift-poll"),
                       ("Targeted survey (% increase)", "anthropic-uplift-survey-pct"),
                       ("Targeted survey (hours saved)", "anthropic-uplift-survey-hours")]:
        out.append(S(slug, "uplift", "Anthropic", "Anthropic: " + name[0].lower() + name[1:], name, "multiplier (×)", N_METR_ANT, METR_ANT,
                     estimate=True,
                     caveat="The question and the sample change between surveys, so the three Anthropic series are not one continuous measure.",
                     note="Read off METR's figure of Anthropic's staff surveys. The x position on the ECI and AECI views is the public frontier, although later polls asked about internal models.",
                     points=[P(r["date"], float(r["multiplier_x"]), label=r["label"], estimate=True)
                             for r in up if r["series"] == name]))
    sv = oai["survey"]
    out.append(S("openai-uplift-survey", "uplift", "OpenAI", "OpenAI: months needed without coding agents", "survey",
                 "multiplier (×)", N_OAI, sv["anchor"],
                 caveat="A single survey, and the comparison is with GitHub Copilot plus ChatGPT, not with no AI.",
                 note="Median of 101 research staff, late August to early September 2026: months their team would need to match last month's work without coding agents.",
                 points=[P("2026-09-01", float(sv["months_to_match_last_month_without_coding_agents_median"]), label="Survey, n=101")]))

    # --- experiments
    out.append(S("openai-experiments", "experiments", "OpenAI", "OpenAI: experiments per active experimenter", "experiments",
                 "multiple of 2025 average", N_OAI, OAI + "#research-experiments",
                 note="Four-week windows ending on each date.",
                 points=[P(d, v) for d, v in oai["experiments"]["values"]]))

    # --- spend
    dip = "OpenAI notes a temporary harness change from 21 August to about 10 September 2026 that depressed recorded token spend."
    out.append(S("openai-spend-median", "spend", "OpenAI", "OpenAI: median researcher", "median", "US$ per day", N_OAI,
                 OAI + "#internal-agent-usage", note="28-day average, kept at every seventh day. Codex, ChatGPT Work and Dots. " + dip,
                 points=[P(d, v) for d, v in oai["spend_median"]["values"]]))
    out.append(S("openai-spend-p90", "spend", "OpenAI", "OpenAI: 90th-percentile researcher", "p90", "US$ per day", N_OAI,
                 OAI + "#internal-agent-usage", note="28-day average, kept at every seventh day. " + dip,
                 points=[P(d, v) for d, v in oai["spend_p90"]["values"]]))
    for area, slug, kind in [("Overall (headcount-weighted)", "openai-ratio-overall", "overall"),
                             ("Pretraining", "openai-ratio-pretraining", "team"),
                             ("Posttraining", "openai-ratio-posttraining", "team"),
                             ("Scaling / Infrastructure", "openai-ratio-scaling", "team"),
                             ("Other", "openai-ratio-other", "team")]:
        out.append(S(slug, "spend-ratio", "OpenAI", "OpenAI: " + area.lower().replace(" (headcount-weighted)", ", all research"), kind,
                     "ratio", N_OAI, OAI + "#internal-agent-usage-relative-to-human-labor-costs", asof="month",
                     note="Monthly, published to one decimal (values near zero show as 0). Labour cost is a three-month trailing average.",
                     points=[P(r["month"] + "-15", r["ratio"]) for r in oai["agent_to_labor_ratio"]["values"] if r["area"] == area]))

    # --- agent working time against human working time
    ah = hrs["agent_hours"]
    ah_cav = "Interactive sessions that employees direct only; fleets of autonomous agents are left out. Human hours are headcount times an assumed 40-hour week, not measured."
    ah_note = ("Agent runtime (inference and active tool use, waits over 30 minutes excluded) divided by human work-hours. Read at four points a month; "
               "month ticks on the image are evenly spaced, so dates are good to about three days. ")
    for col, slug, label, printed in [(1, "anthropic-agent-hours-research", "Anthropic: research organizations", "19×"),
                                      (2, "anthropic-agent-hours-all", "Anthropic: all employees", "6×")]:
        out.append(S(slug, "agent-hours", "Anthropic", label, "team" if col == 1 else "overall", "agent hours per human work-hour", N_EMP, ANT_EMP,
                     estimate=True, caveat=ah_cav, note=ah_note + f"The chart prints the end value as {printed}.",
                     points=[P(r[0], r[col], estimate=True) for r in ah["values"]]))
    wd = use["agent_workdays"]
    ends = wd["other_series_end_values"]
    out.append(S("openai-agent-workdays", "agent-hours", "OpenAI", "OpenAI: agent workdays per researcher per day", "overall",
                 "agent workdays (8 hours) per researcher per day", N_OAI, wd["anchor"],
                 caveat="A different ratio from Anthropic's: eight hours of agent use per researcher per calendar day, not agent hours per human work-hour. Interactive use only, so automations are undercounted.",
                 note="All research, 28-day moving average, kept at every seventh day. By team on 18 October 2026: "
                      + ", ".join(f"{k.lower()} {v}" for k, v in ends.items() if k != "date") + ".",
                 points=[P(d, v) for d, v in wd["values"]]))

    # --- concurrent agents
    cc = use["concurrency"]
    buckets = cc["columns"][1:]
    for n in (4, 8, 16):
        first = next(i for i, b in enumerate(buckets) if b.startswith(f"[{n},"))
        out.append(S(f"openai-concurrency-{n}plus", "concurrency", "OpenAI", f"OpenAI: {n} or more agents at once", f"at least {n}",
                     "% of researchers with recorded activity", N_OAI, cc["anchor"], derived=True,
                     caveat="Sum of OpenAI's published buckets, each rounded to 0.1 of a point, so the total can be off by a few tenths.",
                     note="Researchers are grouped by their average daily peak number of concurrent agents over the trailing 28 days; kept at every seventh window. "
                          + cc["gap"],
                     points=[P(r[0], round(100 * sum(r[1 + first:]), 1)) for r in cc["values"]]))

    # --- horizon
    hz = [r for r in read_csv(DS / "metr-time-horizon" / "horizons.csv") if r["metric_id"] == "openai_delegated_p50"]
    out.append(S("openai-horizon", "horizon", "OpenAI", "OpenAI: 50% time horizon of delegated research tasks", "horizon",
                 "minutes", N_METR_Q4, METR_Q4, derived=True, asof="month",
                 caveat="Task pool not held constant: each month covers whatever tasks researchers chose to delegate, so the rise mixes capability with changing task choice. Fitted by METR, not published by OpenAI.",
                 note="METR's logistic fit to OpenAI's monthly zero-intervention success rates by task length. OpenAI's own figures: " + OAI + "#tasks-delegated-to-models-and-success-rates",
                 points=[P(r["date"], float(r["horizon_min"]), float(r["ci_low_min"]), float(r["ci_high_min"])) for r in hz]))

    # --- share of work done by AI
    ts = oai["task_success"]["values"]
    mid = lambda m: "2026-10-09" if m == "2026-10" else m + "-15"
    months = sorted({r["month"] for r in ts})
    allp = []
    for m in months:
        rows = [r for r in ts if r["month"] == m]
        w = sum(r["share_of_tasks"] for r in rows)
        allp.append(P(mid(m), round(100 * sum(r["midpoint"] * r["share_of_tasks"] for r in rows) / w, 1)))
    oa_cav = "Only tasks researchers chose to delegate, so the mix of tasks changes over time."
    out.append(S("openai-success-all", "automation", "OpenAI", "OpenAI: delegated tasks done with no human intervention, all lengths", "tasks",
                 "% of delegated tasks", N_OAI, OAI + "#tasks-delegated-to-models-and-success-rates", derived=True, asof="month",
                 caveat=oa_cav + " The all-lengths figure is computed here by weighting OpenAI's seven task-length buckets by their published shares.",
                 points=allp))
    for b, slug in [("2–4h", "openai-success-2-4h"), ("4–8h", "openai-success-4-8h")]:
        out.append(S(slug, "automation", "OpenAI", f"OpenAI: same, tasks of {b.replace('h', ' hours').replace('–', ' to ')}", "tasks-long",
                     "% of delegated tasks", N_OAI, OAI + "#tasks-delegated-to-models-and-success-rates", asof="month", caveat=oa_cav,
                     note="Midpoint of OpenAI's partial-identification bounds, with its approximate 95% interval. October covers 1 to 18 October.",
                     points=[P(mid(r["month"]), round(100 * r["midpoint"], 1), round(100 * r["lower"], 1), round(100 * r["upper"], 1))
                             for r in ts if r["duration"] == b]))
    ss = rsi["session_success"]
    for key, name, kind in [("open_ended", "open-ended problems", "sessions"), ("substantial", "substantial tasks", "sessions-other"),
                            ("routine", "routine tasks", "sessions-other"), ("trivial", "trivial tasks", "sessions-other")]:
        out.append(S("anthropic-sessions-" + key.replace("_", "-"), "automation", "Anthropic",
                     "Anthropic: Claude Code sessions succeeding without correction, " + name, kind, "% of sessions", N_RSI, ANT_RSI, estimate=True,
                     caveat="Success is judged by a Claude model, and the mix of work changes over time.",
                     note="Weekly points, each a four-week mean. Most open-ended weeks in 2025 had under 100 sessions.",
                     points=[P(d, v, estimate=True) for d, v in zip(ss["dates"], ss["values"][key]) if v is not None]))
    cs = rsi["code_share"]
    out.append(S("anthropic-code-share", "automation", "Anthropic", "Anthropic: share of merged code written by Claude (lower bound)", "code-share",
                 "% of merged lines", N_RSI, ANT_RSI,
                 caveat="One published figure, stated as “more than 80%”; “low single digits” before February 2025 is not plotted.",
                 points=[P(cs["date"], float(cs["value_pct_lower_bound"]), label="more than 80%")]))
    pr = gdm["pull_requests_by_ai_share"]["values"]
    out.append(S("gdm-pr-98", "automation", "Google DeepMind", "Google DeepMind: pull requests with over 98% of code written by AI", "pull-requests",
                 "% of production pull requests", N_GDM, GDM, derived=True, asof="month",
                 caveat="Sum of the two top bands in Google's chart (over 98% AI-written with under 10 human turns, and 100% with under 3). Production code only.",
                 points=[P(m + "-15", round(v[4] + v[5], 1)) for m, v in sorted(pr.items())]))
    out.append(S("gdm-pr-full", "automation", "Google DeepMind", "Google DeepMind: pull requests fully delegated (100% AI-written, under 3 human turns)", "pull-requests-full",
                 "% of production pull requests", N_GDM, GDM, asof="month",
                 points=[P(m + "-15", v[5]) for m, v in sorted(pr.items())]))

    # --- perplexity
    ppl = read_csv(DS / "perplexity-metrics" / "data.csv")
    out.append(S("openai-loss", "perplexity", "OpenAI", "OpenAI: released models, loss on its internal code test set", "loss",
                 "log-perplexity", "OpenAI, Perplexity and Intelligence (Nov 2026)", OAI_PPL, asof="month",
                 note="Every released model in OpenAI's series; dates are to the month.",
                 points=[P(r["date"], float(r["log_perplexity"]), label=r["model"]) for r in ppl
                         if r["series"] == "OpenAI" and r["measurement_type"] == "direct_openai_eval" and r["is_internal"] == "false"]))
    al = read_csv(DS / "perplexity-metrics" / "anthropic_loss.csv")
    out.append(S("anthropic-loss", "perplexity", "Anthropic", "Anthropic: released models, pretraining loss", "loss",
                 "loss per token", "Anthropic, Measuring model capabilities for pacing the frontier (Dec 2026)", ANT_PPL, asof="month",
                 note="Every released model in Anthropic's chart; dates are to the month.",
                 points=[P(r["date"], float(r["pretraining_loss"]), label=r["model"]) for r in al if r["is_internal"] == "false"]))
    return out


def fmt(v, nd=4):
    if v is None or v == "":
        return ""
    return ("%.*f" % (nd, v)).rstrip("0").rstrip(".")


def build():
    fr = frontiers()
    series = build_series()
    panel_ids = [p[0] for p in PANELS]
    p_cols = ["panel", "order", "title", "about", "y_label", "scale", "reverse", "split", "missing", "n_series", "labs", "first", "last",
              "baseline", "baseline_label"]
    s_cols = ["slug", "panel", "lab", "label", "kind", "unit", "n", "first", "last", "estimate", "derived", "caveat", "note",
              "source_name", "upstream_url", "source_url"]
    o_cols = ["slug", "date", "value", "lo", "hi", "label", "estimate", "eci", "eci_model", "aeci", "aeci_model"]
    p_rows, s_rows, o_rows = [], [], []
    for s in series:
        assert s["panel"] in panel_ids, s["panel"]
        s["points"].sort(key=lambda p: p["date"])
        for p in s["points"]:
            when = month_end(p["date"]) if s["asof"] == "month" else p["date"]
            e = frontier_at(fr, "ECI", s["lab"], when)
            a = frontier_at(fr, "AECI", s["lab"], when)
            o_rows.append([s["slug"], p["date"], fmt(p["value"]), fmt(p["lo"]), fmt(p["hi"]), p["label"], p["estimate"],
                           fmt(e[0], 2) if e else "", e[1] if e else "", fmt(a[0], 2) if a else "", a[1] if a else ""])
        s_rows.append([s["slug"], s["panel"], s["lab"], s["label"], s["kind"], s["unit"], len(s["points"]),
                       s["points"][0]["date"], s["points"][-1]["date"], s["estimate"], s["derived"], s["caveat"], s["note"],
                       s["source_name"], s["upstream_url"],
                       "https://github.com/tecunningham/panelbeater/tree/main/datasets/lab-rd-panel"])
    for i, (pid, title, about, ylab, scale, rev, missing) in enumerate(PANELS):
        mine = [s for s in series if s["panel"] == pid]
        labs = sorted({s["lab"] for s in mine})
        p_rows.append([pid, i, title, about, ylab, scale, rev, "lab" if pid == "perplexity" else "", missing, len(mine), "; ".join(labs),
                       min(s["points"][0]["date"] for s in mine), max(s["points"][-1]["date"] for s in mine),
                       *BASELINES.get(pid, ("", ""))])
    return {"panels.csv": (p_cols, p_rows), "series.csv": (s_cols, s_rows), "points.csv": (o_cols, o_rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="fail if the CSVs on disk differ from a rebuild")
    ap.add_argument("--out-dir", type=Path, default=ROOT, help="write the CSVs here (used by scripts/audit.py)")
    args = ap.parse_args()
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
