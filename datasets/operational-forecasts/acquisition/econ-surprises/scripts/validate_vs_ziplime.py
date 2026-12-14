"""Check that consensus-table 'actual_first_release' values match official
first-release values in ZipLime/us-economic-events (Apache-2.0, built from
BLS/BEA/Census release documents).  Run: python -I scripts/validate_vs_ziplime.py <econ-surprises dir>"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

B = Path(sys.argv[1])
c = pd.read_csv(B / "derived" / "econ_surprises_clean.csv")
e = pd.read_parquet(B / "downloads" / "hf_ziplime_us_economic_events" / "data" / "events" / "part-00000.parquet")
e = e[e.estimate_stage.isna() | e.estimate_stage.isin(["advance", "ADVANCE", "first", "initial"])]
MAP = {"US:NONFARM_PAYROLLS": ("NONFARM_PAYROLLS_CHANGE", 1.0), "US:CPI_MM": ("CPI_ALL_MOM", 1.0),
       "US:CORE_CPI_MM": ("CPI_CORE_MOM", 1.0), "US:UNEMPLOYMENT_RATE": ("UNEMPLOYMENT_RATE", 1.0),
       "US:RETAIL_SALES_MM": ("RETAIL_SALES_MOM", 1.0), "US:INITIAL_CLAIMS": ("INITIAL_JOBLESS_CLAIMS", 1.0),
       "US:DURABLE_GOODS_MM": ("DURABLE_GOODS_ORDERS_MOM", 1.0), "US:PERSONAL_INCOME_MM": ("PERSONAL_INCOME_MOM", 1.0)}
rows = []
for cid, (zi, _) in MAP.items():
    a = c[c.indicator_id == cid][["release_date", "actual_first_release", "units"]]
    z = e[e.indicator == zi][["release_date_et", "actual", "unit"]].rename(columns={"release_date_et": "release_date"})
    z["release_date"] = z.release_date.astype(str)
    m = a.merge(z, on="release_date")
    if m.empty:
        continue
    # unit harmonisation: ZipLime may store payrolls/claims in persons vs thousands
    ratio = np.nanmedian((m.actual / m.actual_first_release).replace([np.inf, -np.inf], np.nan))
    scale = 1000.0 if 500 < abs(ratio) < 2000 else 1.0
    match = np.isclose(m.actual / scale, m.actual_first_release, atol=0.051 if scale == 1 else 0.6)
    rows.append(dict(indicator_id=cid, ziplime_indicator=zi, n_matched_dates=len(m), match_rate=round(match.mean(), 3),
                     scale_applied=scale, first=m.release_date.min(), last=m.release_date.max()))
r = pd.DataFrame(rows)
r.to_csv(B / "derived" / "validation_actuals_vs_ziplime_official_first_release.csv", index=False)
print(r.to_string())
