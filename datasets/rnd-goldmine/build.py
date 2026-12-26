#!/usr/bin/env python3
"""Deterministic offline builder for datasets/rnd-goldmine/.

Parses:
  1. Primary Bloom, Jones, Van Reenen & Webb (2020) MATLAB replication files
     under sources/bloom/ -> bloom_panel.csv (9 domains: Moore's law, 4 crop
     yields, heart disease mortality, cancer mortality, FDA NMEs, US TFP).
  2. Santa Fe Performance Curve Database JSONs under sources/pcdb/ ->
     wright_panel.csv (9 technologies spanning learning rates ~9% to ~50%).
  3. Domain-level OLS beta / learning-rate summary -> summary.csv.

Zero external dependencies (stdlib only), zero network calls, byte-for-byte
deterministic for scripts/audit.py.

Usage:
    python3 datasets/rnd-goldmine/build.py
    python3 datasets/rnd-goldmine/build.py --out-dir /tmp/test-out
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLOOM_DIR = HERE / "sources" / "bloom"
PCDB_DIR = HERE / "sources" / "pcdb"
MODERN_DIR = HERE / "sources" / "modern"


def extract_matlab_matrix(text: str, var_name: str) -> list[list[float | None]]:
    """Extract numeric rows from a MATLAB `var_name = [ ... ];` block."""
    pattern = re.compile(rf"(?m)^\s*{re.escape(var_name)}\s*=\s*\[(.*?)\]\s*;", re.DOTALL)
    m = pattern.search(text)
    if not m:
        raise ValueError(f"Could not locate MATLAB array '{var_name}'")
    block = m.group(1)
    rows: list[list[float | None]] = []
    for raw_line in block.splitlines():
        line = raw_line.split("%", 1)[0].strip()
        if not line:
            continue
        # Handle YYYY-01-01 dates in AggregateBLSIPP.m
        line = re.sub(r"(\d{4})-\d{2}-\d{2}", r"\1", line)
        line = line.replace(",", " ")
        tokens = line.split()
        vals: list[float | None] = []
        ok = True
        for tok in tokens:
            if tok.lower() == "nan":
                vals.append(None)
            else:
                try:
                    vals.append(float(tok))
                except ValueError:
                    ok = False
                    break
        if ok and vals:
            rows.append(vals)
    return rows


def hp_filter_annual(y: list[float], lam: float = 100.0) -> list[float]:
    """Exact Hodrick-Prescott filter via Cholesky/Gaussian elimination on banded 5-diagonal system."""
    n = len(y)
    if n < 4:
        return list(y)
    # Build (I + lam * D2' D2) matrix
    a = [[0.0] * n for _ in range(n)]
    for i in range(n):
        a[i][i] = 1.0
    for i in range(n - 2):
        # D2 row i has [1, -2, 1] at columns i, i+1, i+2
        idx = (i, i + 1, i + 2)
        c = (1.0, -2.0, 1.0)
        for p in range(3):
            for q in range(3):
                a[idx[p]][idx[q]] += lam * c[p] * c[q]
    # Solve a * x = y
    b = list(y)
    for col in range(n):
        piv = a[col][col]
        for r in range(col + 1, min(n, col + 3)):
            f = a[r][col] / piv
            if f == 0.0:
                continue
            for j in range(col, min(n, col + 4)):
                a[r][j] -= f * a[col][j]
            b[r] -= f * b[col]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = b[i]
        for j in range(i + 1, min(n, i + 3)):
            s -= a[i][j] * x[j]
        x[i] = s / a[i][i]
    return x


def log_interp(years: list[int], values: list[float | None]) -> list[float | None]:
    """Log-linear interpolation across interior NaNs (matches BJVW SeedYields.m)."""
    known = [(i, math.log(v)) for i, v in enumerate(values) if v is not None and v > 0]
    if not known:
        return list(values)
    out: list[float | None] = [None] * len(values)
    for k_idx in range(len(known)):
        i0, lv0 = known[k_idx]
        out[i0] = math.exp(lv0)
        if k_idx + 1 < len(known):
            i1, lv1 = known[k_idx + 1]
            span = i1 - i0
            for j in range(i0 + 1, i1):
                frac = (j - i0) / span
                out[j] = math.exp(lv0 + frac * (lv1 - lv0))
    return out


def ols_slope(xs: list[float], ys: list[float]) -> tuple[float, float]:
    """Return (slope, r2) for y ~ a + b*x."""
    n = len(xs)
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = sum((x - mx) ** 2 for x in xs)
    b = num / den if den > 1e-12 else 0.0
    a = my - b * mx
    sse = sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys))
    sst = sum((y - my) ** 2 for y in ys)
    r2 = 1.0 - sse / sst if sst > 1e-12 else 1.0
    return b, r2


def load_scientist_wage() -> dict[int, float]:
    """Parse WageEducation.m (mean nominal income of men 25+ with 4+ years college)."""
    txt = (BLOOM_DIR / "WageEducation.m").read_text(encoding="latin-1")
    mat = extract_matlab_matrix(txt, "eddata")
    wages: dict[int, float] = {}
    for row in mat:
        if row[0] is not None and row[1] is not None:
            wages[int(round(row[0]))] = float(row[1])
    # Extrapolate early years (1948-1966) backward at constant 4.5%/yr if ever needed,
    # though our Bloom domains all start >= 1961 (and 1967+ for dollar-deflated series).
    min_y = min(wages)
    max_y = max(wages)
    # 10-yr growth rate at start/end for clean boundary coverage
    g_lo = math.log(wages[min_y + 10] / wages[min_y]) / 10.0
    g_hi = math.log(wages[max_y] / wages[max_y - 10]) / 10.0
    for y in range(1948, min_y):
        wages[y] = wages[min_y] * math.exp(-g_lo * (min_y - y))
    for y in range(max_y + 1, 2027):
        wages[y] = wages[max_y] * math.exp(g_hi * (y - max_y))
    return wages


def build_bloom_panel() -> list[dict[str, str]]:
    wages = load_scientist_wage()
    raw_series: list[dict] = []

    # 1. Moore's Law: transistor density doubling every 2 yrs (2^((t-1971)/2)), Broad semicon R&D / wage
    intel_txt = (BLOOM_DIR / "IntelGraph.m").read_text(encoding="latin-1")
    intel_mat = extract_matlab_matrix(intel_txt, "data")
    for row in intel_mat:
        yr = int(round(row[0]))
        broad_m = row[3]  # Broad Total ($M nominal, incl. equipment)
        if broad_m is None or yr not in wages:
            continue
        eff_res = (broad_m * 1e6) / wages[yr]
        density = 2.0 ** ((yr - 1971) / 2.0)
        raw_series.append(
            {
                "domain": "Moore's law",
                "category": "Semiconductors",
                "year": yr,
                "input_flow": eff_res,
                "output": density,
                "invert_output": False,
                "input_unit": "semiconductor R&D researcher-years",
                "output_unit": "transistor density (1971 = 1)",
            }
        )

    # 2–5. Agricultural crop yields (Corn, Soybeans, Cotton, Wheat)
    seed_txt = (BLOOM_DIR / "SeedYields.m").read_text(encoding="latin-1")
    seed_mat = extract_matlab_matrix(seed_txt, "data")
    crops = [
        ("Corn yields", 0, "bushels/acre"),
        ("Soybeans yields", 4, "bushels/acre"),
        ("Cotton yields", 8, "lb/acre"),
        ("Wheat yields", 12, "bushels/acre"),
    ]
    for cname, offset, unit in crops:
        yrs = [int(round(r[offset])) for r in seed_mat]
        y_raw = [float(r[offset + 1]) for r in seed_mat]
        rd_raw = [r[offset + 2] for r in seed_mat]  # Seed efficiency R&D ($M)
        y_hp = hp_filter_annual(y_raw, lam=100.0)
        rd_interp = log_interp(yrs, rd_raw)
        for yr, yv, rdv, rdv_raw in zip(yrs, y_hp, rd_interp, rd_raw):
            if rdv is None or yr not in wages:
                continue
            eff_res = (rdv * 1e6) / wages[yr]
            raw_series.append(
                {
                    "domain": cname,
                    "category": "Agriculture",
                    "year": yr,
                    "input_flow": eff_res,
                    "input_interpolated": rdv_raw is None,
                    "output": yv,
                    "invert_output": False,
                    "input_unit": "crop seed R&D researcher-years",
                    "output_unit": f"HP-smoothed yield ({unit})",
                }
            )

    # 6. Heart disease mortality (ages 65-74 deaths per 100K; PubMed publications)
    heart_txt = (BLOOM_DIR / "HeartDisease.m").read_text(encoding="latin-1")
    hmort = {int(round(r[0])): float(r[1]) for r in extract_matlab_matrix(heart_txt, "cmortdata") if r[1] is not None}
    heff = {int(round(r[0])): float(r[1]) for r in extract_matlab_matrix(heart_txt, "effortdata") if r[1] is not None}
    for yr in sorted(heff):
        raw_series.append(
            {
                "domain": "Heart disease mortality",
                "category": "Medicine",
                "year": yr,
                "input_flow": heff[yr],
                "output": hmort.get(yr),
                "invert_output": True,
                "input_unit": "PubMed heart-disease publications",
                "output_unit": "deaths per 100K (ages 65-74, inverted)",
            }
        )

    # 7. Cancer mortality (ages 50+ deaths per 100K; PubMed publications)
    cancer_txt = (BLOOM_DIR / "Cancer.m").read_text(encoding="latin-1")
    cmort = {int(round(r[0])): float(r[2]) for r in extract_matlab_matrix(cancer_txt, "cmortdata") if r[2] is not None}
    ceff = {int(round(r[0])): float(r[1]) for r in extract_matlab_matrix(cancer_txt, "effortdata") if r[1] is not None}
    for yr in sorted(ceff):
        raw_series.append(
            {
                "domain": "Cancer mortality",
                "category": "Medicine",
                "year": yr,
                "input_flow": ceff[yr],
                "output": cmort.get(yr),
                "invert_output": True,
                "input_unit": "PubMed cancer publications",
                "output_unit": "deaths per 100K (ages 50+, inverted)",
            }
        )

    # 8. New molecular entities (cumulative FDA NME approvals since 1970 + pre-1970 stock from NME-Since1938)
    nme_txt = (BLOOM_DIR / "NMEGraph.m").read_text(encoding="latin-1")
    nme_mat = extract_matlab_matrix(nme_txt, "data")
    # Pre-1970 cumulative FDA NMEs (1940-1969 ≈ 750 approvals in BJVW NME-Since1938.xls)
    cum_nme = 750.0
    for row in nme_mat:
        yr = int(round(row[0]))
        rd_m = row[1]
        nme = row[2]
        if rd_m is None or nme is None or yr not in wages:
            continue
        cum_nme += float(nme)
        eff_res = (float(rd_m) * 1e6) / wages[yr]
        raw_series.append(
            {
                "domain": "New molecular entities",
                "category": "Medicine",
                "year": yr,
                "input_flow": eff_res,
                "output": cum_nme,
                "invert_output": False,
                "input_unit": "pharma R&D researcher-years",
                "output_unit": "cumulative FDA NME approvals since 1940",
            }
        )

    # 9. US TFP (BLS private business MFP with R&D/IPP added back; NIPA Total IPP / scientist wage)
    agg_txt = (BLOOM_DIR / "AggregateBLSIPP.m").read_text(encoding="latin-1")
    rnd_mat = extract_matlab_matrix(agg_txt, "datarnd")
    bls_mat = extract_matlab_matrix(agg_txt, "blsdata")
    # datarnd columns: year1, pvtIPP, year2, govtIPP, totalIPP ($B)
    ipp_by_yr = {int(round(r[0])): float(r[4]) for r in rnd_mat if len(r) >= 5 and r[4] is not None}
    # Reconstruct BLS MFP level with R&D and IPP contributions added back (exact AggregateBLSIPP.m logic)
    bls_sorted = sorted(bls_mat, key=lambda r: r[0])
    tfp_adj: dict[int, float] = {}
    prev_lvl = None
    prev_rnd = None
    prev_ipp = None
    cum_log = 0.0
    first_lvl = float(bls_sorted[0][1])
    for i, r in enumerate(bls_sorted):
        yr = int(round(r[0]))
        lvl = float(r[1])
        rnd_i = r[2]
        ipp_i = r[3]
        if i > 0:
            raw_g = math.log(lvl / prev_lvl)
            rc = math.log(rnd_i / prev_rnd) if (rnd_i is not None and prev_rnd is not None) else 0.0
            ic = math.log(ipp_i / prev_ipp) if (ipp_i is not None and prev_ipp is not None) else 0.0
            cum_log += raw_g + rc + ic
        tfp_adj[yr] = first_lvl * math.exp(cum_log)
        prev_lvl, prev_rnd, prev_ipp = lvl, rnd_i, ipp_i

    for yr in sorted(tfp_adj):
        if yr < 1967 or yr not in ipp_by_yr or yr not in wages:
            continue
        eff_res = (ipp_by_yr[yr] * 1e9) / wages[yr]
        raw_series.append(
            {
                "domain": "US TFP",
                "category": "Macroeconomy",
                "year": yr,
                "input_flow": eff_res,
                "output": tfp_adj[yr],
                "invert_output": False,
                "input_unit": "NIPA IP-investment researcher-years",
                "output_unit": "US TFP index (BLS MFP + R&D/IPP)",
            }
        )

    # --- Modern Extensions (archived in sources/modern/) ---
    # 10. AI / GPU Hardware: NVIDIA+AMD+Intel SEC 10-K R&D (wage-deflated) vs Epoch AI frontier ML OP/s per Watt
    sec_data = json.loads((MODERN_DIR / "sec_gpu_firms_rd.json").read_text(encoding="utf-8"))
    firms = sec_data["firms"]
    hw_by_yr: dict[int, float] = {}
    with (MODERN_DIR / "epoch_ml_hardware.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            dstr = (r.get("Release date") or "").strip()
            eff_s = (r.get("Energy efficiency") or "").strip()
            if len(dstr) >= 4 and dstr[:4].isdigit() and eff_s:
                try:
                    yr = int(dstr[:4])
                    val = float(eff_s)
                    if val > 0 and yr >= 2008:
                        hw_by_yr[yr] = max(hw_by_yr.get(yr, 0.0), val)
                except ValueError:
                    pass
    gpu_frontier = 0.0
    for yr in range(2008, 2026):
        nv = firms["NVIDIA"]["rd_usd_millions_by_cy"].get(str(yr))
        am = firms["AMD"]["rd_usd_millions_by_cy"].get(str(yr))
        it = firms["Intel"]["rd_usd_millions_by_cy"].get(str(yr))
        if yr in hw_by_yr:
            gpu_frontier = max(gpu_frontier, hw_by_yr[yr])
        if nv is None or am is None or it is None or gpu_frontier <= 0 or yr not in wages:
            continue
        eff_res = ((nv + am + it) * 1e6) / wages[yr]
        raw_series.append(
            {
                "domain": "AI / GPU hardware",
                "category": "Modern R&D",
                "year": yr,
                "input_flow": eff_res,
                "output": gpu_frontier,
                "invert_output": False,
                "input_unit": "NVIDIA+AMD+Intel SEC R&D researcher-years",
                "output_unit": "Frontier ML OP/s per Watt (Epoch AI)",
            }
        )

    # 11. DNA Sequencing: PubMed DNA/genome sequencing publications vs NHGRI cost per human genome (inverted)
    pm_dna = json.loads((MODERN_DIR / "pubmed_dna_sequencing_counts.json").read_text(encoding="utf-8"))["counts"]
    with (MODERN_DIR / "owid_nhgri_genome_cost.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("Entity") != "World":
                continue
            yr = int(r["Year"])
            cost = float(r["Cost of sequencing a full human genome"])
            pubs = pm_dna.get(str(yr))
            if pubs and pubs > 0 and cost > 0:
                raw_series.append(
                    {
                        "domain": "DNA sequencing",
                        "category": "Modern R&D",
                        "year": yr,
                        "input_flow": float(pubs),
                        "output": cost,
                        "invert_output": True,
                        "input_unit": "PubMed DNA-sequencing publications",
                        "output_unit": "cost per human genome (USD, inverted)",
                    }
                )

    # 12. Stockfish Chess Engine: official-stockfish git commits vs fixed-hardware win-odds multiplier (10^(dElo/400))
    sf_commits = json.loads((MODERN_DIR / "stockfish_commits_by_year.json").read_text(encoding="utf-8"))["commits_by_year"]
    sf_elo_json = json.loads((MODERN_DIR / "stockfish_ncm_elo.json").read_text(encoding="utf-8"))
    sf_elo_by_yr: dict[int, float] = {}
    for ser in sf_elo_json.get("series", []):
        xs = ser.get("x") or []
        ys = ser.get("y") or []
        for x, y in zip(xs, ys):
            if x is None or y is None:
                continue
            yr = int(math.floor(float(x)))
            sf_elo_by_yr[yr] = max(sf_elo_by_yr.get(yr, -1e9), float(y))
    sf_base_elo = sf_elo_by_yr.get(2008)
    if sf_base_elo is not None:
        sf_best_elo = sf_base_elo
        for yr in range(2008, 2027):
            c = sf_commits.get(str(yr))
            if yr in sf_elo_by_yr:
                sf_best_elo = max(sf_best_elo, sf_elo_by_yr[yr])
            if c and c > 0:
                win_odds = 10.0 ** ((sf_best_elo - sf_base_elo) / 400.0)
                raw_series.append(
                    {
                        "domain": "Stockfish chess engine",
                        "category": "Modern R&D",
                        "year": yr,
                        "input_flow": float(c),
                        "output": win_odds,
                        "invert_output": False,
                        "zero_init_stock": True,
                        "input_unit": "Stockfish git commits",
                        "output_unit": "win-odds multiplier vs 2008 (10^(ΔElo/400))",
                    }
                )

    # Compute perpetual-inventory cumulative R&D stock Rbar per domain (exact goldmine.qmd formula)
    by_dom: dict[str, list[dict]] = {}
    for row in raw_series:
        by_dom.setdefault(row["domain"], []).append(row)

    out_rows: list[dict[str, str]] = []
    for dom in sorted(by_dom):
        seq = sorted(by_dom[dom], key=lambda x: x["year"])
        # First-decade growth rate g0 floored at 2%
        k = min(11, len(seq))
        diffs = [math.log(seq[i]["input_flow"] / seq[i - 1]["input_flow"]) for i in range(1, k)]
        g0 = max(0.02, sum(diffs) / len(diffs)) if diffs else 0.02
        init_stock = 0.0 if seq[0].get("zero_init_stock") else (seq[0]["input_flow"] / g0)
        running = init_stock
        for r in seq:
            running += r["input_flow"]
            if r["output"] is None:
                continue
            good = (1.0 / r["output"]) if r["invert_output"] else r["output"]
            out_rows.append(
                {
                    "domain": dom,
                    "category": r["category"],
                    "year": str(r["year"]),
                    "input_flow": f"{r['input_flow']:.6g}",
                    "cum_input": f"{running:.6g}",
                    "init_stock": f"{init_stock:.6g}",
                    "g0": f"{g0:.4f}",
                    "output": f"{r['output']:.6g}",
                    "progress": f"{good:.6g}",
                    "invert_output": "true" if r["invert_output"] else "false",
                    "input_unit": r["input_unit"],
                    "output_unit": r["output_unit"],
                    "input_interpolated": "true" if r.get("input_interpolated") else "false",
                }
            )
    return out_rows


def build_wright_panel() -> list[dict[str, str]]:
    specs = [
        ("Transistors", "Transistor.json", "Price per transistor (2005 USD)", "Cumulative shipments (billions)"),
        ("DRAM", "DRAM.json", "Price per 1,000 bits (2005 USD)", "Cumulative shipments (million Mbit)"),
        ("Hard disk drives", "Hard_Disk_Drive.json", "Price per megabyte (2005 USD)", "Cumulative shipments (terabytes)"),
        ("Solar PV", "Photovoltaics.json", "Price per Wp (USD)", "Cumulative production (MWp)"),
        ("Laser diodes", "Laser_Diode.json", "Price per unit (yen)", "Cumulative shipments (thousands)"),
        ("Low-density polyethylene", "Low_Density_Polyethylene.json", "Price per lb (1958 USD)", "Cumulative production (million lb)"),
        ("Ford Model-T", "Ford_Model-T.json", "Price (1958 USD)", "Cumulative shipments (millions)"),
        ("Primary aluminum", "Primary_Aluminum.json", "Price per lb (1958 USD)", "Cumulative production (thousand short tons)"),
        ("Wind turbines (Denmark)", "Wind_Turbine_(Denmark).json", "Price per kW (DKK)", "Cumulative sales (MW)"),
    ]

    out_rows: list[dict[str, str]] = []
    for label, fname, ylab, xlab in specs:
        raw = json.loads((PCDB_DIR / fname).read_text(encoding="utf-8"))
        # Columns: [price, year, yearly_qty, prev_qty]
        parsed = []
        for row in raw[1:]:
            if len(row) < 3 or row[0] is None or row[1] is None:
                continue
            try:
                price = float(row[0])
                yr = float(row[1])
                qty = float(row[2]) if row[2] is not None else None
                prev = float(row[3]) if len(row) > 3 and row[3] is not None else None
            except (TypeError, ValueError):
                continue
            if price > 0:
                parsed.append((yr, price, qty, prev))
        parsed.sort(key=lambda x: x[0])

        # Build cumulative production cleanly
        cum = 0.0
        has_started = False
        for yr, price, qty, prev in parsed:
            if not has_started:
                if prev is not None and prev > 0:
                    cum = prev
                    has_started = True
                elif qty is not None and qty > 0:
                    cum = qty
                    has_started = True
                    out_rows.append(
                        {
                            "technology": label,
                            "year": f"{yr:g}",
                            "cum_production": f"{cum:.6g}",
                            "unit_cost": f"{price:.6g}",
                            "inv_cost": f"{(1.0 / price):.6g}",
                            "input_unit": xlab,
                            "output_unit": ylab,
                            "source_file": fname,
                        }
                    )
                    continue
                else:
                    continue
            if qty is not None and qty > 0:
                cum += qty
            elif prev is not None and prev > cum:
                cum = prev
            else:
                continue
            out_rows.append(
                {
                    "technology": label,
                    "year": f"{yr:g}",
                    "cum_production": f"{cum:.6g}",
                    "unit_cost": f"{price:.6g}",
                    "inv_cost": f"{(1.0 / price):.6g}",
                    "input_unit": xlab,
                    "output_unit": ylab,
                    "source_file": fname,
                }
            )

    # --- Modern Experience Curves (OWID / IRENA 2025-2026 / Way 2026 / Ziegler & Trancik 2021) ---
    # 10. Solar PV modules (1975–2025)
    with (MODERN_DIR / "owid_solar_pv_wright.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("Entity") != "World":
                continue
            p_s = (r.get("Solar PV module cost") or "").strip()
            c_s = (r.get("Cumulative installed solar PV capacity") or "").strip()
            if not p_s or not c_s:
                continue
            price = float(p_s)
            cum = float(c_s)
            if price > 0 and cum > 0:
                out_rows.append(
                    {
                        "technology": "Solar PV modules (1975–2025)",
                        "year": str(int(r["Year"])),
                        "cum_production": f"{cum:.6g}",
                        "unit_cost": f"{price:.6g}",
                        "inv_cost": f"{(1.0 / price):.6g}",
                        "input_unit": "Cumulative installed capacity (MW)",
                        "output_unit": "Module price per W (2025 USD)",
                        "source_file": "modern/owid_solar_pv_wright.csv",
                    }
                )

    # 11. Lithium-ion battery cells (1991–2023)
    with (MODERN_DIR / "owid_liion_battery_wright.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("Entity") != "World":
                continue
            p_s = (r.get("Price of lithium-ion battery cells") or "").strip()
            c_s = (r.get("Cumulative production of lithium-ion batteries") or "").strip()
            if not p_s or not c_s:
                continue
            price = float(p_s)
            cum = float(c_s)
            if price > 0 and cum > 0:
                out_rows.append(
                    {
                        "technology": "Lithium-ion battery cells",
                        "year": str(int(r["Year"])),
                        "cum_production": f"{cum:.6g}",
                        "unit_cost": f"{price:.6g}",
                        "inv_cost": f"{(1.0 / price):.6g}",
                        "input_unit": "Cumulative global production (GWh)",
                        "output_unit": "Cell price per kWh (2024 USD)",
                        "source_file": "modern/owid_liion_battery_wright.csv",
                    }
                )

    # 12. Global onshore wind (2000–2025, IRENA 2026)
    wind_cap: dict[int, float] = {}
    with (MODERN_DIR / "owid_wind_capacity.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("Entity") == "World" and (r.get("Wind") or "").strip():
                wind_cap[int(r["Year"])] = float(r["Wind"])
    with (MODERN_DIR / "owid_lcoe.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("Entity") != "World":
                continue
            yr = int(r["Year"])
            lcoe_s = (r.get("Onshore wind") or "").strip()
            if not lcoe_s or yr not in wind_cap:
                continue
            price = float(lcoe_s)
            cum = wind_cap[yr]
            if price > 0 and cum > 0:
                out_rows.append(
                    {
                        "technology": "Global onshore wind (2000–2025)",
                        "year": str(yr),
                        "cum_production": f"{cum:.6g}",
                        "unit_cost": f"{price:.6g}",
                        "inv_cost": f"{(1.0 / price):.6g}",
                        "input_unit": "Cumulative global wind capacity (GW)",
                        "output_unit": "Onshore wind LCOE (USD/kWh)",
                        "source_file": "modern/owid_lcoe.csv",
                    }
                )

    return out_rows


def build_summary(bloom_rows: list[dict[str, str]], wright_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    summary: list[dict[str, str]] = []

    by_b: dict[str, list[dict[str, str]]] = {}
    for r in bloom_rows:
        by_b.setdefault(r["domain"], []).append(r)
    for dom in sorted(by_b):
        seq = by_b[dom]
        # β from log(Rbar) ~ β * log(good), matching goldmine.qmd line 402
        xs = [math.log(float(r["progress"])) for r in seq]
        ys = [math.log(float(r["cum_input"])) for r in seq]
        beta, r2 = ols_slope(xs, ys)
        summary.append(
            {
                "panel": "bloom",
                "series": dom,
                "category": seq[0]["category"],
                "year_start": seq[0]["year"],
                "year_end": seq[-1]["year"],
                "n_obs": str(len(seq)),
                "beta": f"{beta:.3f}",
                "elasticity_inv_beta": f"{(1.0 / beta):.4f}" if abs(beta) > 1e-6 else "",
                "learning_rate_pct": "",
                "r2": f"{r2:.4f}",
            }
        )

    by_w: dict[str, list[dict[str, str]]] = {}
    for r in wright_rows:
        by_w.setdefault(r["technology"], []).append(r)
    for tech in sorted(by_w):
        seq = by_w[tech]
        xs = [math.log(float(r["cum_production"])) for r in seq]
        ys = [math.log(float(r["unit_cost"])) for r in seq]
        slope, r2 = ols_slope(xs, ys)
        b = -slope
        lr = 100.0 * (1.0 - 2.0 ** (-b))
        beta = (1.0 / b) if b > 1e-6 else float("nan")
        cat = "Modern Wright" if seq[0]["source_file"].startswith("modern/") else "Wright's law"
        summary.append(
            {
                "panel": "wright",
                "series": tech,
                "category": cat,
                "year_start": str(int(float(seq[0]["year"]))),
                "year_end": str(int(float(seq[-1]["year"]))),
                "n_obs": str(len(seq)),
                "beta": f"{beta:.3f}" if math.isfinite(beta) else "",
                "elasticity_inv_beta": f"{b:.4f}",
                "learning_rate_pct": f"{lr:.1f}",
                "r2": f"{r2:.4f}",
            }
        )

    return summary


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def build(out_dir: Path) -> None:
    bloom_rows = build_bloom_panel()
    wright_rows = build_wright_panel()
    summary_rows = build_summary(bloom_rows, wright_rows)

    write_csv(
        out_dir / "bloom_panel.csv",
        [
            "domain",
            "category",
            "year",
            "input_flow",
            "cum_input",
            "init_stock",
            "g0",
            "output",
            "progress",
            "invert_output",
            "input_unit",
            "output_unit",
            "input_interpolated",
        ],
        bloom_rows,
    )
    write_csv(
        out_dir / "wright_panel.csv",
        [
            "technology",
            "year",
            "cum_production",
            "unit_cost",
            "inv_cost",
            "input_unit",
            "output_unit",
            "source_file",
        ],
        wright_rows,
    )
    write_csv(
        out_dir / "summary.csv",
        [
            "panel",
            "series",
            "category",
            "year_start",
            "year_end",
            "n_obs",
            "beta",
            "elasticity_inv_beta",
            "learning_rate_pct",
            "r2",
        ],
        summary_rows,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Build rnd-goldmine CSV tables offline.")
    parser.add_argument("--out-dir", type=Path, default=HERE)
    args = parser.parse_args()
    build(args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
