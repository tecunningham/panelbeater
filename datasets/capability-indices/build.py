#!/usr/bin/env python3
"""Offline deterministic build for /datasets/capability-indices/.

Reads ONLY local archived files under sources/ (plus ../eci-frontier/models.csv):
  - ../eci-frontier/models.csv            -> ECI (Epoch AI)
  - sources/anthropic_pacing.html         -> AECI (Anthropic Dec 4, 2026 Fig. 2 embedded CSV)
  - sources/openai_jagged.html            -> OCI / OECI (OpenAI Nov 18, 2026 embedded Vega-Lite spec)
  - sources/metr_mci.json                 -> MCI (METR Nov 20, 2026 official Figure 12 JSON)
  - sources/gemini_4_carbon.pdf (p.14)    -> GCI v2 (digitized directly from embedded PDF figure)
  - sources/gemini_4_argon.pdf (p.76)     -> GCI v1 (digitized directly from embedded PDF figure)
  - sources/artificial_analysis_progress_index.csv -> AAPI (Artificial Analysis Progress Index v1,
                                             the rows behind the "Over Time" chart on artificialanalysis.ai/trends)

When --write-overlays is passed (or when building into the dataset directory), also writes
visual audit overlays:
  - sources/audit_gci_v2.png
  - sources/audit_gci_v1.png
marking every detected axis tick, diamond centroid, and 95% CI error bar for visual auditing.

Usage:
    python3 datasets/capability-indices/build.py [--out-dir DIR] [--write-overlays]
"""

from __future__ import annotations

import argparse
import csv
import datetime
import io
import json
import re
from collections import Counter
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "sources"


def decyear_to_iso(yfloat: float) -> str:
    yr = int(yfloat)
    frac = yfloat - yr
    d0 = datetime.date(yr, 1, 1)
    d1 = datetime.date(yr + 1, 1, 1)
    days = round(frac * (d1 - d0).days)
    return (d0 + datetime.timedelta(days=days)).isoformat()


def infer_lab(model: str, provider_hint: str = "") -> str:
    p = (provider_hint or "").strip()
    if p:
        mapping = {
            "OpenAI": "OpenAI",
            "Anthropic": "Anthropic",
            "Google": "Google DeepMind",
            "Google DeepMind": "Google DeepMind",
            "DeepMind": "Google DeepMind",
            "Meta": "Meta AI",
            "Meta AI": "Meta AI",
            "xAI": "xAI",
            "DeepSeek": "DeepSeek",
            "Alibaba": "Alibaba",
            "Moonshot": "Moonshot",
            "Mistral": "Mistral AI",
            "Mistral AI": "Mistral AI",
        }
        if p in mapping:
            return mapping[p]
    m = model.lower()
    if any(k in m for k in ("gpt-", "o1", "o3", "o4", "codex", "astra")):
        return "OpenAI"
    if any(k in m for k in ("claude", "opus", "sonnet", "haiku", "fable", "mythos", "internal model")):
        return "Anthropic"
    if "gemini" in m:
        return "Google DeepMind"
    if "grok" in m:
        return "xAI"
    if "deepseek" in m:
        return "DeepSeek"
    if "llama" in m:
        return "Meta AI"
    if "qwen" in m:
        return "Alibaba"
    if "kimi" in m:
        return "Moonshot"
    if "mistral" in m:
        return "Mistral AI"
    if "glm" in m:
        return "Z.ai (Zhipu AI)"
    return "Other"


def extract_json_at(text: str, start_brace: int) -> str:
    depth = 0
    in_str = False
    esc = False
    for i in range(start_brace, len(text)):
        c = text[i]
        if esc:
            esc = False
            continue
        if c == "\\" and in_str:
            esc = True
            continue
        if c == '"':
            in_str = not in_str
        elif not in_str:
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return text[start_brace : i + 1]
    raise ValueError("Unbalanced JSON braces in archived HTML")


def extract_aeci() -> list[dict]:
    html = (SOURCES / "anthropic_pacing.html").read_text(encoding="utf-8", errors="ignore")
    pos = html.find("ant,2026.597")
    if pos == -1:
        raise ValueError("Could not locate AECI Figure 2 CSV in sources/anthropic_pacing.html")
    start = html.rfind("series,x,y", 0, pos)
    end = html.find('"', pos)
    csv_raw = html[start:end].replace("\\n", "\n")

    out = []
    for ln in csv_raw.strip().splitlines():
        parts = ln.split(",")
        if len(parts) < 4 or parts[0] in ("series", "group"):
            continue
        ser, xstr, ystr, model = parts[0], parts[1], parts[2], parts[3]
        try:
            xf, yf = float(xstr), float(ystr)
        except ValueError:
            continue
        out.append(
            {
                "index": "AECI",
                "model": model.strip(),
                "lab": "OpenAI" if ser == "oai" else "Anthropic",
                "date": decyear_to_iso(xf),
                "score": f"{yf:.2f}",
                "ci_low": "",
                "ci_high": "",
                "is_internal": "true" if ser == "int" else "false",
                "source": "Anthropic (2026-12-04) Measuring model capabilities for pacing the frontier, Fig. 2",
            }
        )
    return out


def extract_oci() -> list[dict]:
    html = (SOURCES / "openai_jagged.html").read_text(encoding="utf-8", errors="ignore")
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html)
    spec = None
    for ch in chunks:
        if "OpenAI ECI over time" in ch:
            unesc = ch.encode("utf-8").decode("unicode_escape", errors="ignore")
            pos = unesc.find('"title":"OpenAI ECI over time"')
            brace = unesc.rfind('{"$schema"', 0, pos)
            spec = json.loads(extract_json_at(unesc, brace))
            break
    if spec is None:
        raise ValueError("Could not locate OECI Vega-Lite spec in sources/openai_jagged.html")

    out = []
    for r, iv in zip(spec["datasets"]["releases"], spec["datasets"]["intervals"]):
        lab = "OpenAI" if r.get("provider") == "OpenAI" else infer_lab(r["model"])
        out.append(
            {
                "index": "OCI",
                "model": r["model"],
                "lab": lab,
                "date": r["release"],
                "score": f"{float(r['score']):.2f}",
                "ci_low": f"{float(iv['low']):.2f}",
                "ci_high": f"{float(iv['high']):.2f}",
                "is_internal": "false",
                "source": "OpenAI (2026-11-18) Research acceleration: The jagged frontier (OECI Vega-Lite data)",
            }
        )
    return out


def extract_mci() -> list[dict]:
    mci = json.loads((SOURCES / "metr_mci.json").read_text(encoding="utf-8"))
    out = []
    for r in mci["panels"][0]["tables"][0]["rows"]:
        out.append(
            {
                "index": "MCI",
                "model": r["model"],
                "lab": infer_lab(r["model"]),
                "date": r["released"],
                "score": f"{float(r['mci']):.2f}",
                "ci_low": f"{float(r['mci_low_95']):.2f}",
                "ci_high": f"{float(r['mci_high_95']):.2f}",
                "is_internal": "false",
                "source": "METR (2026-11-20) Q4 2026 Capability Update (irt-ability-vs-release-date.json)",
            }
        )
    return out


AA_LAB = {
    "Google": "Google DeepMind",
    "Meta": "Meta AI",
    "Mistral": "Mistral AI",
    "Z.ai": "Z.ai (Zhipu AI)",
    "Kimi": "Moonshot",
    "SpaceXAI": "xAI",
}


def extract_aapi() -> list[dict]:
    """Artificial Analysis Progress Index v1: each creator's successive leading models.

    The source file holds the rows behind the chart "Artificial Analysis Progress Index, Over Time"
    as read from the page on 2026-12-18 (scores are whole numbers there). Rows whose date_type is
    "Availability Change Date" repeat a model at a later date and are skipped. The eci_model column
    is this site's own hand-made crosswalk to Epoch's model names (blank = no confident match); the
    dashboard uses it only to fit the linear map onto the ECI scale.
    """
    out = []
    with (SOURCES / "artificial_analysis_progress_index.csv").open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["date_type"] != "Release Date":
                continue
            out.append(
                {
                    "index": "AAPI",
                    "model": r["model"],
                    "lab": AA_LAB.get(r["creator"], r["creator"]),
                    "date": r["date"],
                    "score": f"{float(r['progress_index_v1']):.2f}",
                    "ci_low": "",
                    "ci_high": "",
                    "is_internal": "false",
                    "source": "Artificial Analysis (read 2026-12-18) Progress Index v1, Over Time chart, artificialanalysis.ai/trends",
                    "eci_model": r["eci_model"],
                }
            )
    return out


def digitize_gemini_pdf_plot(
    pdf_path: Path,
    page_1idx: int,
    y_vals: list[float],
    x_dates: list[datetime.date],
    blue_labels: list[str],
    brown_label: str | None = None,
    overlay_path: Path | None = None,
) -> list[tuple[str, str, float, float, float]]:
    """Deterministically extract embedded Matplotlib PNG from PDF page and digitize diamond centroids & error bars."""
    doc = pymupdf.open(pdf_path)
    page = doc[page_1idx - 1]
    imgs = page.get_images(full=True)
    if not imgs:
        raise ValueError(f"No embedded raster figure on {pdf_path.name} p.{page_1idx}")
    base = doc.extract_image(imgs[0][0])
    im = Image.open(io.BytesIO(base["image"])).convert("RGB")
    W, H = im.size
    px = im.load()

    # Locate Matplotlib plot background box (faint blue-gray tint vs white margins)
    bg_cols = [
        x for x in range(W)
        if sum(1 for y in range(100, H - 150, 5) if px[x, y][2] > px[x, y][0] + 1 and px[x, y][0] > 230) > (H - 250) // 10
    ]
    bg_rows = [
        y for y in range(H)
        if sum(1 for x in range(200, W - 100, 10) if px[x, y][2] > px[x, y][0] + 1 and px[x, y][0] > 230) > (W - 300) // 20
    ]
    left_x, right_x = min(bg_cols) - 1, max(bg_cols) + 1
    top_y, bottom_y = min(bg_rows) - 1, max(bg_rows) + 1

    def find_ticks_1d(vals_fn, lo: int, hi: int) -> list[float]:
        runs = []
        in_run = False
        st = 0
        for v in range(lo, hi):
            if vals_fn(v) and not in_run:
                st = v
                in_run = True
            elif not vals_fn(v) and in_run:
                runs.append((st + v - 1) / 2.0)
                in_run = False
        return runs

    y_major = find_ticks_1d(lambda y: min(sum(px[x, y]) for x in range(left_x - 7, left_x - 4)) < 350, top_y, bottom_y + 1)
    x_major = find_ticks_1d(lambda x: min(sum(px[x, y]) for y in range(bottom_y + 5, bottom_y + 8)) < 350, left_x, right_x + 1)

    if len(y_major) != len(y_vals) or len(x_major) != len(x_dates):
        raise ValueError(
            f"{pdf_path.name} p.{page_1idx}: expected {len(y_vals)} y-ticks & {len(x_dates)} x-ticks, "
            f"detected {len(y_major)} & {len(x_major)}"
        )

    def to_y(yp: float) -> float:
        return y_vals[0] + (yp - y_major[0]) * (y_vals[-1] - y_vals[0]) / (y_major[-1] - y_major[0])

    def to_date(xp: float) -> str:
        d0, d1 = x_dates[0].toordinal(), x_dates[-1].toordinal()
        return datetime.date.fromordinal(int(round(d0 + (xp - x_major[0]) * (d1 - d0) / (x_major[-1] - x_major[0])))).isoformat()

    def scan_error_bar(mx: float, my: float, bar_color_fn) -> tuple[int, int]:
        """Walk vertically up and down from diamond center along x≈mx to find 95% CI error bar caps."""
        xi = int(round(mx))
        # Walk up (decreasing y) allowing up to 4px anti-aliasing gap
        y_top = int(round(my))
        gap = 0
        for y in range(int(round(my)), top_y + 2, -1):
            if any(bar_color_fn(*px[x, y]) for x in range(max(left_x + 1, xi - 2), min(right_x, xi + 3))):
                y_top = y
                gap = 0
            else:
                gap += 1
                if gap > 4:
                    break
        # Walk down (increasing y)
        y_bot = int(round(my))
        gap = 0
        for y in range(int(round(my)), bottom_y - 2):
            if any(bar_color_fn(*px[x, y]) for x in range(max(left_x + 1, xi - 2), min(right_x, xi + 3))):
                y_bot = y
                gap = 0
            else:
                gap += 1
                if gap > 4:
                    break
        return y_top, y_bot

    def find_diamonds(color_fn, bar_color_fn, min_core: int = 140) -> list[tuple[float, float, int, int]]:
        mask = set()
        for y in range(top_y + 4, bottom_y - 4):
            for x in range(left_x + 4, right_x - 4):
                if x < left_x + 560 and y < top_y + 225:
                    continue  # skip legend box
                if color_fn(*px[x, y]):
                    mask.add((x, y))
        visited = set()
        comps = []
        for pt in mask:
            if pt in visited:
                continue
            stack = [pt]
            visited.add(pt)
            comp = []
            while stack:
                cx, cy = stack.pop()
                comp.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if (nx, ny) in mask and (nx, ny) not in visited:
                        visited.add((nx, ny))
                        stack.append((nx, ny))
            if len(comp) >= 120:
                yc = Counter(p[1] for p in comp)
                xc = Counter(p[0] for p in comp)
                core = [p for p in comp if yc[p[1]] >= 9 and xc[p[0]] >= 9]
                if len(core) >= min_core:
                    mx = sum(p[0] for p in core) / len(core)
                    my = sum(p[1] for p in core) / len(core)
                    yt, yb = scan_error_bar(mx, my, bar_color_fn)
                    comps.append((mx, my, yt, yb))
        comps.sort(key=lambda t: t[0])
        return comps

    blue_core = lambda r, g, b: b > 170 and r < 85 and g < 115
    blue_bar = lambda r, g, b: b > 155 and (b - r) > 55 and g < 155
    brown_core = lambda r, g, b: r > 125 and g < 95 and b < 60 and (r - b) > 80
    brown_bar = lambda r, g, b: r > 120 and (r - b) > 55 and g < 130

    b_pts = find_diamonds(blue_core, blue_bar, min_core=140)
    if len(b_pts) != len(blue_labels):
        raise ValueError(f"{pdf_path.name}: expected {len(blue_labels)} blue diamonds, found {len(b_pts)}")

    labeled: list[tuple[str, float, float, int, int]] = [
        (lbl, mx, my, yt, yb) for lbl, (mx, my, yt, yb) in zip(blue_labels, b_pts)
    ]

    if brown_label:
        br_pts = find_diamonds(brown_core, brown_bar, min_core=180)
        if len(br_pts) != 1:
            raise ValueError(f"{pdf_path.name}: expected 1 brown diamond for {brown_label}, found {len(br_pts)}")
        mx, my, yt, yb = br_pts[0]
        labeled.append((brown_label, mx, my, yt, yb))

    results = []
    draw = ImageDraw.Draw(im) if overlay_path else None
    if draw:
        # Mark detected axis ticks in magenta
        for ym in y_major:
            draw.line([(left_x - 16, ym), (left_x + 8, ym)], fill=(220, 0, 180), width=2)
        for xm in x_major:
            draw.line([(xm, bottom_y - 8), (xm, bottom_y + 16)], fill=(220, 0, 180), width=2)

    for lbl, mx, my, yt, yb in labeled:
        dt = to_date(mx)
        val = to_y(my)
        lo = to_y(yb)
        hi = to_y(yt)
        results.append((lbl, dt, val, lo, hi))
        if draw:
            # Red crosshair on digitized diamond centroid
            draw.line([(mx - 14, my), (mx + 14, my)], fill=(235, 20, 20), width=2)
            draw.line([(mx, my - 14), (mx, my + 14)], fill=(235, 20, 20), width=2)
            # Green caps on digitized 95% CI error bar bounds
            draw.line([(mx - 10, yt), (mx + 10, yt)], fill=(0, 170, 60), width=3)
            draw.line([(mx - 10, yb), (mx + 10, yb)], fill=(0, 170, 60), width=3)
            draw.text((mx + 16, my - 12), f"{dt} | {val:.2f} [{lo:.2f},{hi:.2f}]", fill=(180, 0, 0))

    if overlay_path:
        im.save(overlay_path)

    return results


def build(out_dir: Path, write_overlays: bool = False) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []

    # 1. ECI (from sibling /datasets/eci-frontier/models.csv)
    eci_csv = HERE.parent / "eci-frontier/models.csv"
    # Label ECI rows with the retrieval date of the archived Epoch file they were built from,
    # so the label cannot go stale when eci-frontier is refreshed.
    eci_manifest = json.loads((HERE.parent / "eci-frontier/sources/sources.json").read_text(encoding="utf-8"))
    eci_snapshot = next(s["retrieved_at"][:10] for s in eci_manifest["sources"] if s["filename"] == "eci_scores.csv")
    with eci_csv.open("r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.append(
                {
                    "index": "ECI",
                    "model": r["model"],
                    "lab": r["lab"],
                    "date": r["date"],
                    "score": r["eci"],
                    "ci_low": r["eci_lo"],
                    "ci_high": r["eci_hi"],
                    "is_internal": "false",
                    "source": f"Epoch AI ECI snapshot {eci_snapshot}",
                }
            )

    # 2. AECI, OCI, MCI
    rows.extend(extract_aeci())
    rows.extend(extract_oci())
    rows.extend(extract_mci())

    # 3. GCI v2 (Gemini 4 Carbon Safety Report p.14 Fig. 3.1)
    gci_v2_pts = digitize_gemini_pdf_plot(
        SOURCES / "gemini_4_carbon.pdf",
        page_1idx=14,
        y_vals=[140, 130, 120, 110, 100, 90, 80, 70],
        x_dates=[datetime.date(2025, 12, 1)] + [datetime.date(2026, m, 1) for m in range(1, 12)],
        blue_labels=[
            "Gemini 3 Flash",
            "Gemini 3.1 Pro",
            "Gemini 3.5 Flash",
            "Gemini 3.6 Flash",
            "Gemini 3.7 Flash",
            "Gemini 3.8 Flash",
            "Gemini 4 Argon",
        ],
        brown_label="Gemini 4 Carbon",
        overlay_path=(SOURCES / "audit_gci_v2.png") if write_overlays else None,
    )
    for model, dt, sc, lo, hi in gci_v2_pts:
        rows.append(
            {
                "index": "GCI",
                "model": model,
                "lab": "Google DeepMind",
                "date": dt,
                "score": f"{sc:.2f}",
                "ci_low": f"{lo:.2f}",
                "ci_high": f"{hi:.2f}",
                "is_internal": "false",
                "source": "Google DeepMind (2026-11) Gemini 4 Carbon Safety Report, Fig. 3.1 (GCI v2 digitized from PDF)",
            }
        )

    # 4. GCI v1 (Gemini 4 Argon Safety Report p.76 Fig. 3.13)
    gci_v1_pts = digitize_gemini_pdf_plot(
        SOURCES / "gemini_4_argon.pdf",
        page_1idx=76,
        y_vals=[3.5, 3.0, 2.5, 2.0, 1.5, 1.0, 0.5],
        x_dates=[
            datetime.date(2024, 10, 1),
            datetime.date(2024, 12, 1),
            datetime.date(2025, 2, 1),
            datetime.date(2025, 4, 1),
            datetime.date(2025, 6, 1),
            datetime.date(2025, 8, 1),
            datetime.date(2025, 10, 1),
            datetime.date(2025, 12, 1),
            datetime.date(2026, 2, 1),
            datetime.date(2026, 4, 1),
            datetime.date(2026, 6, 1),
            datetime.date(2026, 8, 1),
            datetime.date(2026, 10, 1),
        ],
        blue_labels=[
            "Gemini 1.5 Pro",
            "Gemini 2.0 Flash Thinking",
            "Gemini 2.5 Pro (03-25)",
            "Gemini 2.5 Pro (06-05)",
            "Gemini 3 Pro",
            "Gemini 3.1 Pro",
            "Gemini 3.5 Flash",
            "Gemini 3.6 Flash",
            "Gemini 3.7 Flash",
            "Gemini 3.8 Flash",
            "Gemini 4 Argon",
        ],
        overlay_path=(SOURCES / "audit_gci_v1.png") if write_overlays else None,
    )
    for model, dt, sc, lo, hi in gci_v1_pts:
        rows.append(
            {
                "index": "GCI-v1",
                "model": model,
                "lab": "Google DeepMind",
                "date": dt,
                "score": f"{sc:.3f}",
                "ci_low": f"{lo:.3f}",
                "ci_high": f"{hi:.3f}",
                "is_internal": "false",
                "source": "Google DeepMind (2026-10) Gemini 4 Argon Safety Report, Fig. 3.13 (GCI v1 digitized from PDF)",
            }
        )

    # 5. Artificial Analysis Progress Index v1
    rows.extend(extract_aapi())

    cols = ["index", "model", "lab", "date", "score", "ci_low", "ci_high", "is_internal", "source", "eci_model"]
    for r in rows:
        r.setdefault("eci_model", "")
    with (out_dir / "data.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    ap.add_argument("--write-overlays", action="store_true")
    args = ap.parse_args()
    build(args.out_dir, write_overlays=args.write_overlays or (args.out_dir.resolve() == HERE))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
