#!/usr/bin/env python3
"""Offline derivation of the `ledgers` group of curve-bending-series.

    derive(src) -> {slug: cumulative step-series dict}

`src` is datasets/curve-bending-series/sources/upstream/ledgers/. It holds

  * <slug>.csv   one hand-built ledger per slug. Every row names the archived
                 original it was read from (`evidence`: one or more
                 ``docs/<file>::<verbatim quote>`` items separated by `` || ``),
                 a human-readable `location` (section / table row / page), and
                 `verified` = yes | partial | no with `verify_note`.
  * docs/        the archived originals (fetched by acquisition/ledgers/fetch.py).

Before building, every evidence quote is checked against its archived file
(HTML -> text, or the raw file for quotes prefixed `raw:`; Wikipedia API JSON -> wikitext; PDFs via the pdftotext extract
stored next to them; whitespace, case, typographic quotes and dashes are
normalized). A missing quote raises, so a ledger row can never silently drift
from its source.

The construction follows the reference figure code (data logic only):
  lib/cumulative.py staircase_chart / events_chart / ledger_remaining_chart and
  lib/dates.py year_fraction; x rounded to 4 places, y exact. `now` is
  lib/dates.py NOW for AS_OF_DATE 2026-12-07 (= 2026.9309), which is what
  lib/cumulative writes into every sidecar; we match it rather than using the
  retrieval date (2026-12-14 would be 2026.9500).

Rows enter a series only if `include` (where the column exists) is "yes" and
`verified` is not "no".

Stdlib only, deterministic. Run as a script to verify all evidence and print
a comparison against the vendored sources/<slug>.json.
"""

from __future__ import annotations

import csv
import html
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

SLUGS = ["algorithms-cifar10", "algorithms-gurobi", "integer-factorization", "math-hilbert",
         "math-landau", "math-millennium", "math-smale", "math-sphere-packing",
         "math-sums-autoconvolution", "matrix-omega"]

AS_OF = date(2026, 12, 7)   # lib/dates.py AS_OF_DATE
NOW = AS_OF.year + (AS_OF.timetuple().tm_yday - 1) / 365.25


def year_fraction(value: str) -> float:
    """lib/dates.py year_fraction: YYYY, YYYY-MM (mid-month), YYYY-MM-DD."""
    parts = [int(p) for p in value.split("-")]
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        return parts[0] + (parts[1] - 0.5) / 12
    day = date(*parts[:3])
    return day.year + (day.timetuple().tm_yday - 1) / 365.25


# ------------------------------------------------------------ evidence check
_TEXT_CACHE: dict[Path, str] = {}
_TRANS = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-",
                        "—": "-", "−": "-", " ": " ", " ": " ", "​": ""})


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_TRANS)
    return re.sub(r"\s+", " ", text).strip().lower()


def _html_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return html.unescape(raw)


def doc_text(path: Path) -> str:
    if path in _TEXT_CACHE:
        return _TEXT_CACHE[path]
    name = path.name
    if name.endswith(".pdf"):
        path_txt = path.with_name(name + ".txt")
        raw = path_txt.read_text(encoding="utf-8", errors="replace")
    else:
        raw = path.read_text(encoding="utf-8", errors="replace")
        if name.startswith("wiki_") and name.endswith(".json"):
            raw = json.loads(raw)["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]
        elif name.startswith("zenodo_") and name.endswith(".json"):
            raw = _html_text(json.dumps(json.loads(raw), ensure_ascii=False))
        elif name.endswith(".json"):
            raw = json.dumps(json.loads(raw), ensure_ascii=False)
        elif name.endswith(".html"):
            raw = _html_text(raw)
    text = _norm(raw)
    _TEXT_CACHE[path] = text
    return text


def check_evidence(src: Path, slug: str, row: dict) -> None:
    # items are "docs/<file>::<quote>" joined by " || "; split only where the next item starts with "docs/",
    # because wikitext table quotes themselves contain "||"
    items = [item.strip() for item in re.split(r" \|\| (?=docs/)", row["evidence"]) if item.strip()]
    if row["verified"] in ("yes", "partial") and not items:
        raise ValueError(f"{slug}: row without evidence: {row}")
    for item in items:
        doc, _, quote = item.partition("::")
        path = src / doc
        if not path.exists() and not (doc.endswith(".pdf") and path.with_name(path.name + ".txt").exists()):
            raise FileNotFoundError(f"{slug}: evidence document missing: {doc}")
        if quote.startswith("raw:"):  # match against the raw file (e.g. an HTML <meta> date)
            quote = quote[4:]
            haystack = _norm(path.read_text(encoding="utf-8", errors="replace"))
        else:
            haystack = doc_text(path)
        if _norm(quote) not in haystack:
            raise ValueError(f"{slug}: quote not found in {doc}: {quote!r}")


def read_ledger(src: Path, slug: str) -> list[dict]:
    with open(src / f"{slug}.csv", newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        check_evidence(src, slug, row)
    return rows


def usable(row: dict) -> bool:
    return row.get("include", "yes") == "yes" and row["verified"] != "no"


def _series(label: str, xs: list[float], ys: list[float]) -> dict:
    return {"label": label, "x": [round(x, 4) for x in xs], "y": list(ys)}


def staircase(*, better: str, title: str, subtitle: str, ylabel: str, series: list[dict], ylog: bool,
              source_label: str, source_url: str, tentative: list[dict] | None = None) -> dict:
    out = {"better": better, "kind": "staircase", "now": round(NOW, 4), "series": series,
           "source_label": source_label, "source_url": source_url, "subtitle": subtitle, "title": title,
           "ylabel": ylabel, "ylog": ylog}
    if tentative:
        out["tentative"] = tentative
    return out


def wiki_permalink(src: Path, filename: str) -> str:
    rev = json.loads((src / "docs" / filename).read_text())["query"]["pages"][0]["revisions"][0]["revid"]
    return f"https://en.wikipedia.org/w/index.php?oldid={rev}"


# ------------------------------------------------------------ per-slug builders
def cifar10(src: Path) -> dict:
    rows = [r for r in read_ledger(src, "algorithms-cifar10") if usable(r) and r["date"] >= "2022"]
    rows.sort(key=lambda r: r["date"])
    return staircase(
        better="down", title="CIFAR-10 speedrun: standing record",
        subtitle="Seconds to 94% accuracy on one A100; lower is better", ylabel="Seconds to 94% accuracy",
        series=[_series("", [year_fraction(r["date"]) for r in rows], [float(r["seconds"]) for r in rows])],
        ylog=True,
        source_label="record times and dates read from the hlb-CIFAR10, cifar10-airbench and hiverge "
                     "cifar10-speedrun README histories, arXiv:2404.00498 and the Fulcrum write-up",
        source_url="https://github.com/KellerJordan/cifar10-airbench")


def gurobi(src: Path) -> dict:
    rows = sorted((r for r in read_ledger(src, "algorithms-gurobi") if usable(r)), key=lambda r: r["date"])
    xs, ys = [2022.0], [1.0]
    for r in rows:
        xs.append(year_fraction(r["date"]))
        ys.append(ys[-1] * float(r["release_speedup"]))
    return staircase(
        better="up", title="Gurobi MILP speed: cumulative speedup",
        subtitle="Cumulative vendor-reported speedup over v9.5 on fixed machines; higher is better",
        ylabel="Speedup factor vs v9.5", series=[_series("", xs, ys)], ylog=False,
        source_label="Gurobi release press releases (newsroom); vendor-run MIP/MILP 'overall' speed-up "
                     "versus the previous major version",
        source_url=rows[0]["source_url"])


def factorization(src: Path) -> dict:
    rows = sorted((r for r in read_ledger(src, "integer-factorization")
                   if r["domain"] == "integer_factorization" and usable(r)), key=lambda r: r["date"])
    xs, ys, best = [], [], 0
    for r in rows:
        digits = int(r["digits"])
        if digits > best:
            best = digits
            xs.append(year_fraction(r["date"]))
            ys.append(float(digits))
    return staircase(
        better="up", title="Integer factorization: standing record",
        subtitle="Largest hard semiprime factored, in decimal digits; higher is better",
        ylabel="Decimal digits of largest factored semiprime", series=[_series("", xs, ys)], ylog=False,
        source_label="the RSA Factoring Challenge record list (Wikipedia 'RSA numbers') and the "
                     "record-setters' own announcements",
        source_url=wiki_permalink(src, "wiki_rsa_numbers.json"))


def problem_ledger(src: Path, slug: str, source_label: str, source_url: str) -> dict:
    """lib/cumulative.ledger_remaining_chart, data logic only."""
    rows = read_ledger(src, slug)
    total = len(rows)
    list_year = int(rows[0]["list_year"])
    dated = sorted(((int(r["resolved_year"]), r) for r in rows
                    if r["status"] == "resolved" and r["resolved_year"]),
                   key=lambda item: (item[0], item[1]["problem_id"]))
    claimed = sorted(((int(r["resolved_year"]), r) for r in rows
                      if r["status"] == "claimed" and r["resolved_year"]),
                     key=lambda item: (item[0], item[1]["problem_id"]))
    start = min([list_year, *(year for year, _ in dated)])
    xs, ys, remaining = [float(start)], [float(total)], total
    for year, _ in dated:
        remaining -= 1
        xs.append(float(year))
        ys.append(float(remaining))
    tentative = None
    if claimed:
        steps = sorted([(y, "resolved") for y, _ in dated] + [(y, "claimed") for y, _ in claimed])
        t_xs, t_ys, left = [float(start)], [float(total)], total
        for year, _ in steps:
            left -= 1
            t_xs.append(float(year))
            t_ys.append(float(left))
        tentative = [_series("", t_xs, t_ys)]
    out = {"better": "down", "kind": "remaining", "now": round(NOW, 4),
           "series": [_series("", xs, ys)], "source_label": source_label, "source_url": source_url,
           "subtitle": "Scored rows minus cumulative dated resolutions; undated statuses do not move the line",
           "title": rows[0]["list_name"], "ylabel": "Rows without a dated resolution", "ylog": False}
    if tentative:
        out["tentative"] = tentative
    return out


def sphere_packing(src: Path) -> dict:
    rows = [r for r in read_ledger(src, "math-sphere-packing") if usable(r)]
    rows.sort(key=lambda r: int(r["year"]))
    dates = [r["year"] for r in rows]
    xs, ys, running = [year_fraction(dates[0])], [0.0], 0.0
    for d in dates:
        running += 1.0
        xs.append(year_fraction(d))
        ys.append(running)
    return {"better": "up", "kind": "events", "now": round(NOW, 4), "series": [_series("", xs, ys)],
            "source_label": "published improvements to the asymptotic sphere-packing lower bound, as "
                            "surveyed in arXiv:2312.10026 and arXiv:2606.13313, plus the cited preprints",
            "source_url": "https://arxiv.org/abs/2606.13313",
            "subtitle": "Cumulative count of published improvements; the bound's changing functional form "
                        "precludes one numeric axis",
            "title": "Sphere-packing lower bound: cumulative record steps",
            "ylabel": "Cumulative improvements to the bound", "ylog": False}


def sums_autoconvolution(src: Path) -> dict:
    rows = [r for r in read_ledger(src, "math-sums-autoconvolution") if usable(r)]
    series = []
    for problem in ("6.44", "6.3"):
        local = sorted((r for r in rows if r["problem"] == problem),
                       key=lambda r: (int(r["year"]), int(r["step"])))
        series.append(_series(local[0]["quantity"], [float(r["year"]) for r in local],
                              [float(r["value"]) for r in local]))
    return staircase(
        better="up", title="Sums-and-differences and autoconvolution constants: standing records",
        subtitle="Two related standing lower-bound ladders; higher is better", ylabel="Best known lower bound",
        series=series, ylog=False,
        source_label="arXiv:2511.02864 (Problems 6.3 and 6.44) and the works it cites, dated by its bibliography",
        source_url="https://arxiv.org/abs/2511.02864")


def omega(src: Path) -> dict:
    rows = [r for r in read_ledger(src, "matrix-omega") if usable(r)]
    return staircase(
        better="down", title="Matrix-multiplication exponent ω: standing record",
        subtitle="Best proved asymptotic upper bound; lower is better", ylabel="Best proved upper bound on ω",
        series=[_series("", [float(r["year"]) for r in rows], [float(r["omega"]) for r in rows])], ylog=False,
        source_label="Wikipedia 'Computational complexity of matrix multiplication', timeline table, with the "
                     "2024 and 2026 rows checked against their arXiv listings",
        source_url=wiki_permalink(src, "wiki_computational_complexity_of_matrix_multiplication.json"))


def derive(src: Path) -> dict[str, object]:
    src = Path(src)
    return {
        "algorithms-cifar10": cifar10(src),
        "algorithms-gurobi": gurobi(src),
        "integer-factorization": factorization(src),
        "math-hilbert": problem_ledger(src, "math-hilbert", "Wikipedia, Hilbert's problems (status table)",
                                       wiki_permalink(src, "wiki_hilberts_problems.json")),
        "math-landau": problem_ledger(src, "math-landau", "Wikipedia, Landau's problems",
                                      wiki_permalink(src, "wiki_landaus_problems.json")),
        "math-millennium": problem_ledger(src, "math-millennium",
                                          "Clay Mathematics Institute problem pages and statements",
                                          "https://www.claymath.org/millennium-problems/"),
        "math-smale": problem_ledger(src, "math-smale", "Wikipedia, Smale's problems (status table)",
                                     wiki_permalink(src, "wiki_smales_problems.json")),
        "math-sphere-packing": sphere_packing(src),
        "math-sums-autoconvolution": sums_autoconvolution(src),
        "matrix-omega": omega(src),
    }


# ------------------------------------------------------------ comparison
def _compare(slug: str, new: dict, old: dict) -> str:
    lines = [f"== {slug}"]
    for key in ("kind", "better", "now", "ylog"):
        if new.get(key) != old.get(key):
            lines.append(f"  {key}: vendored {old.get(key)!r} -> derived {new.get(key)!r}")
    for which in ("series", "tentative"):
        a, b = old.get(which) or [], new.get(which) or []
        if not a and not b:
            continue
        if len(a) != len(b):
            lines.append(f"  {which}: {len(a)} lines vendored vs {len(b)} derived")
        for i in range(max(len(a), len(b))):
            sa = list(zip(a[i]["x"], a[i]["y"])) if i < len(a) else []
            sb = list(zip(b[i]["x"], b[i]["y"])) if i < len(b) else []
            label = (b[i] if i < len(b) else a[i])["label"]
            removed = [p for p in sa if p not in sb]
            added = [p for p in sb if p not in sa]
            lines.append(f"  {which}[{label!r}]: {len(sa)} pts vendored, {len(sb)} derived, "
                         f"{len(sa) - len(removed)} identical")
            if removed:
                lines.append(f"    only vendored: {removed}")
            if added:
                lines.append(f"    only derived:  {added}")
            # max abs diff of the step value (last y at each x) on x present in both
            va, vb = dict(sa), dict(sb)
            diffs = [abs(vb[x] - va[x]) for x in vb if x in va]
            if diffs:
                lines.append(f"    max |dy| on shared x: {max(diffs):.6g}")
    return "\n".join(lines)


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    src = here.parent / "sources" / "upstream" / "ledgers"
    out = derive(src)
    print(f"all evidence quotes verified against archived documents in {src}")
    for slug in SLUGS:
        vendored = here.parent / "sources" / f"{slug}.json"
        print(_compare(slug, out[slug], json.loads(vendored.read_text())))
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1, ensure_ascii=False))
