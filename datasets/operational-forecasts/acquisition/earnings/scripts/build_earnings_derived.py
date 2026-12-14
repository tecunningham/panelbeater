"""Derive earnings-consensus summaries from what could legitimately be downloaded.

1. sovai/earnings_surprise (Hugging Face; weekly model panel -> deduplicated to one row
   per ticker x announcement). EPS consensus AT announcement only (no fixed horizons).
2. Alpha Vantage demo responses for IBM (EARNINGS, EARNINGS_ESTIMATES, INCOME_STATEMENT):
   a one-ticker sample showing the fixed-horizon fields (7/30/60/90 days ago) that a
   keyed pull would provide.
Run: python -I scripts/build_earnings_derived.py <earnings dir>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

B = Path(sys.argv[1])
DL, OUT = B / "downloads", B / "derived"
OUT.mkdir(exist_ok=True)

# ---- 1. sovai ---------------------------------------------------------------
d = pd.read_parquet(DL / "hf_sovai_earnings_surprise" / "earnings_surprise.parquet")
a = (d.drop_duplicates(["ticker", "date_pub"])
       [["ticker", "date_pub", "estimated_earning", "actual_earning_result", "eps_surprise"]]
       .rename(columns={"date_pub": "announcement_date", "estimated_earning": "eps_consensus_at_announcement",
                        "actual_earning_result": "eps_actual"}))
a["announcement_date"] = pd.to_datetime(a.announcement_date).dt.strftime("%Y-%m-%d")
a = a.dropna(subset=["eps_consensus_at_announcement", "eps_actual"]).sort_values(["ticker", "announcement_date"])
a["surprise"] = (a.eps_actual - a.eps_consensus_at_announcement).round(6)
a["abs_pct_surprise"] = np.where(a.eps_consensus_at_announcement.abs() >= 0.10,
                                 (a.surprise.abs() / a.eps_consensus_at_announcement.abs()).round(6), np.nan)
pre = a[a.announcement_date < "2023-01-01"].groupby("ticker").surprise.agg(["std", "count"])
pre = pre[(pre["count"] >= 8) & (pre["std"] > 0)]
a = a.merge(pre["std"].rename("sd_pre2023"), left_on="ticker", right_index=True, how="left")
a["std_abs_surprise"] = (a.surprise.abs() / a.sd_pre2023).round(6)
a["naive_prev_actual"] = a.groupby("ticker").eps_actual.shift(1)  # seasonal issues: simple baseline only
a["std_abs_naive_error"] = ((a.eps_actual - a.naive_prev_actual).abs() / a.sd_pre2023).round(6)
a.to_csv(OUT / "sovai_eps_consensus_at_announcement.csv", index=False)

a["year"] = a.announcement_date.str[:4]
a["month"] = a.announcement_date.str[:7]
def summ(g):
    s = g.std_abs_surprise
    return pd.Series({"n_announcements": len(g), "n_tickers": g.ticker.nunique(),
                      "median_abs_pct_surprise": g.abs_pct_surprise.median(),
                      "n_std": s.notna().sum(), "mean_std_abs_surprise": s.mean(), "median_std_abs_surprise": s.median(),
                      "median_std_abs_naive_error": g.std_abs_naive_error.median(),
                      "share_beat": (g.surprise > 0).mean(), "share_exact": (g.surprise == 0).mean()})
for per in ["year", "month"]:
    r = a.groupby(per).apply(summ, include_groups=False).round(4)
    r.to_csv(OUT / f"sovai_eps_surprise_{'annual' if per == 'year' else 'monthly'}_summary.csv")
print(a.groupby("year").apply(summ, include_groups=False).round(3).to_string())

# ---- 2. Alpha Vantage IBM sample -----------------------------------------------
ern = json.load(open(DL / "alphavantage_demo_IBM" / "EARNINGS_IBM.json"))["quarterlyEarnings"]
est = json.load(open(DL / "alphavantage_demo_IBM" / "EARNINGS_ESTIMATES_IBM.json"))["estimates"]
inc = json.load(open(DL / "alphavantage_demo_IBM" / "INCOME_STATEMENT_IBM.json"))["quarterlyReports"]
E = pd.DataFrame(ern).rename(columns={"fiscalDateEnding": "fiscal_period_end"})
S = pd.DataFrame([x for x in est if x["horizon"] == "fiscal quarter"]).rename(columns={"date": "fiscal_period_end"})
I = pd.DataFrame(inc)[["fiscalDateEnding", "totalRevenue"]].rename(columns={"fiscalDateEnding": "fiscal_period_end", "totalRevenue": "revenue_actual_reported"})
m = E.merge(S, on="fiscal_period_end", how="inner").merge(I, on="fiscal_period_end", how="left")
keep = ["fiscal_period_end", "reportedDate", "reportTime", "reportedEPS", "estimatedEPS", "eps_estimate_average",
        "eps_estimate_average_7_days_ago", "eps_estimate_average_30_days_ago", "eps_estimate_average_60_days_ago",
        "eps_estimate_average_90_days_ago", "eps_estimate_analyst_count", "revenue_estimate_average",
        "revenue_estimate_analyst_count", "revenue_actual_reported"]
m = m[keep].sort_values("fiscal_period_end")
m.insert(0, "ticker", "IBM")
m.to_csv(OUT / "alphavantage_IBM_sample_fixed_horizon.csv", index=False)
print(m.tail(8).to_string())
