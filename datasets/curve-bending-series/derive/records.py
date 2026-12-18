#!/usr/bin/env python3
"""Offline derivation of the `records` group of curve-bending-series.

    derive(src) -> {slug: cumulative step-series dict}

`src` is datasets/curve-bending-series/sources/upstream/records/ (filled by
acquisition/records/fetch.py). Stdlib only, deterministic. Each returned dict
has the keys of the vendored sources/<slug>.json (better, kind, now, series,
source_label, source_url, subtitle, title, ylabel, ylog [, tentative]) and is
built the way the reference figure code builds its cumulative sidecar
(lib/cumulative.py: counts_chart / events_chart / remaining_chart /
staircase_chart; x rounded to 4 places, y exact).

`now` is the latest upstream date in the archived data for that slug (latest
event / build / commit). For the three periodic-count series the last period
is incomplete, so `now` is the retrieval date recorded in sources.json, the day
through which the upstream count is valid (github's last quarter is complete,
so its `now` is that quarter's end).

Hand-curated rows (judgment the pages cannot give mechanically) live in
annotations/*.csv; each row cites original evidence, and the quote is checked
against the archived file here (PDF quotes are checked by
`acquisition/records/fetch.py verify`).

Run as a script to print a comparison against the vendored sources/<slug>.json.
"""

from __future__ import annotations

import csv
import gzip
import html
import io
import json
import re
import tarfile
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path

SLUGS = ["algorithms-cvrplib", "algorithms-enwik9", "algorithms-miplib", "algorithms-stockfish",
         "math-alphaevolve-records", "math-frontiermath-open", "math-optimization-constants",
         "output-arxiv", "output-crossref", "output-github-pushes"]


# ------------------------------------------------------------ date helpers
def year_fraction(value: str) -> float:
    """lib/dates.py year_fraction: YYYY, YYYY-MM (mid-month), YYYY-MM-DD."""
    parts = [int(p) for p in value.split("-")]
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        return parts[0] + (parts[1] - 0.5) / 12
    day = date(*parts[:3])
    return day.year + (day.timetuple().tm_yday - 1) / 365.25


def period_bounds(label: str) -> tuple[float, float]:
    """lib/dates.py period_bounds for YYYY, YYYY-Qn, YYYY-MM."""
    if re.fullmatch(r"\d{4}", label):
        y = int(label)
        return y, y + 1
    q = re.fullmatch(r"(\d{4})-Q([1-4])", label)
    if q:
        y, n = int(q.group(1)), int(q.group(2))
        return y + (n - 1) / 4, y + n / 4
    m = re.fullmatch(r"(\d{4})-(\d{2})", label)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        return y + (mo - 1) / 12, y + mo / 12
    raise ValueError(label)


def r4(xs):
    return [round(x, 4) for x in xs]


def sidecar(*, kind, better, title, subtitle, ylabel, now, source_label, source_url,
            series, ylog=False, tentative=None) -> dict:
    d = {
        "better": better, "kind": kind, "now": round(now, 4),
        "series": [{"label": lbl, "x": r4(xs), "y": list(ys)} for lbl, xs, ys in series],
        "source_label": source_label, "source_url": source_url,
        "subtitle": subtitle, "title": title, "ylabel": ylabel, "ylog": ylog,
    }
    if tentative:
        d["tentative"] = [{"label": lbl, "x": r4(xs), "y": list(ys)} for lbl, xs, ys in tentative]
    return d


def counts(period_labels, values, now):
    """lib/cumulative.counts_chart: step at each period end, capped at now."""
    running = 0.0
    xs, ys = [period_bounds(period_labels[0])[0]], [0.0]
    for label, v in zip(period_labels, values):
        running += v
        xs.append(min(period_bounds(label)[1], now))
        ys.append(running)
    return xs, ys


def events(dates, weights=None):
    """lib/cumulative.events_chart: step at each event's own date."""
    weights = weights if weights is not None else [1.0] * len(dates)
    xs, ys, running = [year_fraction(dates[0])], [0.0], 0.0
    for d, w in zip(dates, weights):
        running += w
        xs.append(year_fraction(d))
        ys.append(running)
    return xs, ys


def page_text(raw: str) -> str:
    raw = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    return norm(html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def norm(s: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", s).split())


def quote_in(src: Path, rel: str, quote: str) -> bool:
    raw = (src / rel).read_text(encoding="utf-8", errors="replace")
    q = norm(html.unescape(quote))
    return q in norm(raw) or q in page_text(raw)


def read_annotations(src: Path, name: str) -> list[dict]:
    with open(src / "annotations" / name, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def retrieved(src: Path, filename: str) -> date:
    for e in json.loads((src / "sources.json").read_text()):
        if e["filename"] == filename:
            return datetime.fromisoformat(e["retrieved_at"].replace("Z", "+00:00")).date()
    raise KeyError(filename)


# ------------------------------------------------------------ CVRPLIB
class _Items:
    """Text of each <div class="list-group-item p-3"> (reference fetch.py)."""

    def __init__(self, page: str):
        from html.parser import HTMLParser

        items: list[str] = []

        class P(HTMLParser):
            def __init__(self):
                super().__init__()
                self.depth, self.cur = 0, None

            def handle_starttag(self, tag, attrs):
                classes = (dict(attrs).get("class") or "").split()
                if tag == "div" and self.cur is None and {"list-group-item", "p-3"} <= set(classes):
                    self.cur, self.depth = [], 1
                elif self.cur is not None and tag == "div":
                    self.depth += 1

            def handle_endtag(self, tag):
                if self.cur is None or tag != "div":
                    return
                self.depth -= 1
                if self.depth == 0:
                    items.append(" ".join(" ".join(self.cur).split()))
                    self.cur = None

            def handle_data(self, data):
                if self.cur is not None:
                    self.cur.append(data)

        P().feed(page)
        self.items = items


def cvrplib_events(src: Path) -> list[dict]:
    rows, seen = [], set()
    pages = sorted((src / "cvrplib").glob("updates_page_*.html"))
    for path in pages:
        for text in _Items(path.read_text(encoding="utf-8")).items:
            m = re.match(r"([A-Z][a-z]+ \d{1,2}, \d{4})", text)
            if not m:
                continue
            recorded = datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()
            inst = [(re.sub(r"^X-(?!n)", "X-n", n), o.replace(",", ""))
                    for n, o in re.findall(r"\b(X-(?:n)?\d+-k\d+)\s*\(([\d,.]+)\)", text)]
            kinds = []
            if re.search(r"improv|BKS", text, re.I):
                kinds.append("objective_improvement")
            if re.search(r"proven optimal|proved optimal", text, re.I):
                kinds.append("optimality_proof")
            for k in kinds:
                for i, o in inst:
                    key = (recorded, i, o, k)
                    if key not in seen:
                        seen.add(key)
                        rows.append({"recorded_date": recorded, "instance": i, "objective": o,
                                     "event_type": k})
    return sorted(rows, key=lambda r: (r["recorded_date"], r["event_type"], r["instance"], r["objective"]))


def cvrplib(src: Path) -> dict:
    COHORT = 100  # the X set is one designed cohort of 100 instances (Uchoa et al. 2017)
    rows = cvrplib_events(src)
    xs = [min(year_fraction(r["recorded_date"]) for r in rows)]
    ys = [float(COHORT)]
    proved: set[str] = set()
    for r in sorted(rows, key=lambda r: r["recorded_date"]):
        if r["event_type"] != "optimality_proof" or r["instance"] in proved:
            continue
        proved.add(r["instance"])
        xs.append(year_fraction(r["recorded_date"]))
        ys.append(float(COHORT - len(proved)))
    now = max(year_fraction(r["recorded_date"]) for r in rows)
    return sidecar(kind="remaining", better="down",
                   title="CVRPLIB X instances: unproven remaining",
                   subtitle="The fixed 100-instance cohort minus instances with a posted optimality proof",
                   ylabel="Instances without optimality proof", now=now,
                   source_label="CVRPLIB Updates",
                   source_url="https://galgos.inf.puc-rio.br/cvrplib/index.php/en/updates/",
                   series=[("", xs, ys)])


# ------------------------------------------------------------ enwik9
MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def enwik9_table(src: Path) -> list[dict]:
    """Rows of the prize page's 'Author (enwik9)' table, skipping the 'You?' target row."""
    page = (src / "enwik9" / "prize.hutter1.net.html").read_text(encoding="utf-8", errors="replace")
    start = page.find("Author (enwik9)")
    end = page.find("</table>", start)
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page[start:end], re.S):
        cells = [norm(html.unescape(re.sub(r"<[^>]+>", " ", c))) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) < 6:
            continue
        m = re.fullmatch(r"(\d{1,2})\.([A-Z][a-z]{2}) (\d{4})", cells[1])
        size = re.fullmatch(r"(\d{2,3}'\d{3}'\d{3})", cells[3])
        if not (m and size):
            continue  # the "You? / 202? / <99'420'425" target row
        rows.append({"date": f"{m.group(3)}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}",
                     "author": cells[0], "program": cells[2].replace(" ...", ""),
                     "total_bytes": int(size.group(1).replace("'", "")),
                     "award": "pre-prize" not in cells[5]})
    return sorted(rows, key=lambda r: r["date"])


def enwik9(src: Path) -> dict:
    table = enwik9_table(src)
    pending = read_annotations(src, "enwik9_pending.csv")
    for p in pending:
        for q in (p["status_quote"], p["total_quote"]):
            if not quote_in(src, "enwik9/mattmahoney_dc_text.html", q):
                raise ValueError(f"enwik9 pending quote not in LTCB page: {q!r}")
        if f"{int(p['total_bytes']):,}" not in p["total_quote"]:
            raise ValueError(f"enwik9 total not in its quote: {p}")
    prize = sorted([(r["date"], r["total_bytes"]) for r in table]
                   + [(p["date"], int(p["total_bytes"])) for p in pending])

    def line(entries):
        return [("", [year_fraction(d) for d, _ in entries], [b / 1e6 for _, b in entries])]

    now = max(year_fraction(d) for d, _ in prize)
    return sidecar(kind="staircase", better="down",
                   title="Hutter Prize enwik9: standing record",
                   subtitle="Standing CPU-capped records on the 1 GB corpus; lower total size is better",
                   ylabel="Total size, MB (program + archive)", now=now,
                   source_label="prize.hutter1.net record table; pending entries from mattmahoney.net/dc/text.html",
                   source_url="https://prize.hutter1.net/",
                   series=line([(r["date"], r["total_bytes"]) for r in table]),
                   tentative=line(prize) if pending else None)


# ------------------------------------------------------------ MIPLIB
MIPLIB_START = "2019-08-26"  # solution counts: from solufile version 8, the first release with per-kind counts
MIPLIB_STATUS = "Problems with a status advance"
MIPLIB_SOLUTIONS = "Improved best-known solutions"


def miplib_releases(src: Path) -> list[dict]:
    page = (src / "miplib" / "news.html").read_text(encoding="utf-8")
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) != 2:
            continue
        d = norm(html.unescape(re.sub(r"<[^>]+>", " ", tds[0])))
        text = norm(html.unescape(re.sub(r"<[^>]+>", " ", tds[1])))
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                day = datetime.strptime(d, fmt).date().isoformat()
                break
            except ValueError:
                day = None
        if day is None:
            continue

        def grab(*patterns):
            return sum(int(m) for p in patterns for m in re.findall(p, text, re.I))

        # Status advances: one count per problem per release whose status moved
        # forward. A problem leaves "open" when it is solved to proven optimality
        # or proven infeasible/unbounded (the log's wording for this changed in
        # 2024 from "new optimal solutions" to "updated from open to hard/easy"),
        # and moves from "hard" to "easy" once a solver finishes it within the
        # library's time limit. Backward moves and corrections ("easy to hard",
        # "corrected from hard to open", "optimal to easy") are not counted, and
        # are not subtracted.
        status = grab(r"(\d+) (?:previously open|additional) instances have been solved",
                      r"(\d+) instances have been reported solved for the first time",
                      r"(\d+) are proven optimal", r"(\d+) new optimal solution",
                      r"(\d+) additional optimal",
                      r"(\d+) previous solutions have been marked as optimal",
                      r"(\d+) instances? updated from (?:open to (?:hard|easy)|hard to easy)",
                      r"(\d+) instances? updated to (?:easy|infeasible)")
        status += len(re.findall(r"moved from .hard. to .easy.", text))
        # "a new optimal solution for the previously known optimal objective
        # value" is another solution to a problem already solved: no status change.
        status -= len(re.findall(r"new optimal solution for the previously known optimal", text, re.I))

        better = optimal = first = first_solution = status_only = 0
        if day >= MIPLIB_START:
            better = grab(r"(\d+) better incumbent", r"(\d+) updated incumbent solutions",
                          r"(\d+) incumbent solution submissions", r"another (\d+) instances have improving",
                          r"(\d+) improved incumbent solutions", r"(\d+) new solutions have been added")
            optimal = grab(r"(\d+) new optimal solution", r"(\d+) additional optimal",
                           r"(\d+) are proven optimal")
            # First known solutions announced as solutions (the problem stays open).
            first_solution = grab(r"(\d+) of which on instances for which no solution was known",
                                  r"(\d+) are the first known solutions")
            # "Instance X previously tagged infeasible was found feasible": a first feasible solution.
            first_solution += len(re.findall(r"previously tagged infeasible was found feasible", text, re.I))
            first = first_solution + grab(r"(\d+) instances have been reported solved for the first time")
            # Ledger rule: open-to-hard/easy status changes count as first feasible
            # solutions, unless the same clause says the instances were shown
            # infeasible/unbounded (no finite incumbent).
            for n, tail in re.findall(r"(\d+) instances? updated from open to (?:hard|easy)((?:, with [^.,]*?(?: and [^.,]*?)?)?)(?=[.,])", text, re.I):
                no_incumbent = sum(int(x) for x in re.findall(r"(\d+) (?:infeasible|unbounded)", tail))
                first += int(n) - no_incumbent
            status_only = grab(r"(\d+) previous solutions have been marked as optimal")
            # "N improved incumbents, of which F are first known and O proven optimal"
            # and "N new solutions, F of which on instances with none": make disjoint.
            if re.search(r"of which", text):
                sub = first_solution + (optimal if re.search(r"are proven optimal", text) else 0)
                better -= sub
        if better + optimal + first + status_only + status == 0:
            continue  # announcements without solution or status counts (tools, maintainers, ...)
        out.append({"release_date": day, "better_incumbents": better, "new_optimal_solutions": optimal,
                    "first_known_feasible": first, "first_solution": first_solution,
                    "optimal_status_only": status_only, "status_advances": status, "text": text})
    return sorted(out, key=lambda r: r["release_date"])


def miplib(src: Path) -> dict:
    rows = miplib_releases(src)
    moved = [r for r in rows if r["status_advances"]]
    sx, sy = events([r["release_date"] for r in moved], [r["status_advances"] for r in moved])
    sol = [r for r in rows if r["better_incumbents"] + r["first_solution"]]
    ix, iy = events([r["release_date"] for r in sol],
                    [r["better_incumbents"] + r["first_solution"] for r in sol])
    return sidecar(kind="events", better="up", title="MIPLIB 2017: problems with a status advance",
                   subtitle="Mixed-integer programming test problems (MIPLIB 2017, about 1,065) newly solved "
                            "or moved from hard to easy; cumulative",
                   ylabel="Count to date",
                   now=max(sx + ix), source_label="MIPLIB 2017 News Log",
                   source_url="https://miplib.zib.de/news.html",
                   series=[(MIPLIB_STATUS, sx, sy), (MIPLIB_SOLUTIONS, ix, iy)])


# ------------------------------------------------------------ Stockfish
_STR = r'"(?:[^"\\]|\\.)*"'
_ENTRY = re.compile(rf'\["([0-9a-f]{{40}})","(\d{{4}}-\d\d-\d\d)T[\d:]+",(?:{_STR}|null),'
                    rf'({_STR}|null),\[(-?\d+(?:\.\d+)?),(\d+(?:\.\d+)?)\]')


def stockfish_builds(src: Path) -> list[dict]:
    page = html.unescape((src / "stockfish" / "nextchessmove_dev-builds.html")
                         .read_text(encoding="utf-8", errors="replace"))
    rows, seen = [], set()
    for sha, day, release, elo, err in _ENTRY.findall(page):
        if sha in seen:
            continue
        seen.add(sha)
        rows.append({"date": day, "release": json.loads(release) or "", "elo": float(elo), "err": err})
    return rows  # upstream (test) order, as the reference CSV keeps it


def stockfish(src: Path) -> dict:
    rows = stockfish_builds(src)
    return sidecar(kind="staircase", better="up", title="Stockfish dev builds: measured strength",
                   subtitle="Every tested build's Elo vs Stockfish 15 on fixed hardware; higher is better",
                   ylabel="Elo vs Stockfish 15", now=max(year_fraction(r["date"]) for r in rows),
                   source_label="nextchessmove.com fixed-machine development-build tests",
                   source_url="https://nextchessmove.com/dev-builds",
                   series=[("", [year_fraction(r["date"]) for r in rows], [r["elo"] for r in rows])])


# ------------------------------------------------------------ AlphaEvolve
def alphaevolve(src: Path) -> dict:
    rows = read_annotations(src, "alphaevolve_record_steps.csv")
    for r in rows:
        f = r["evidence_file"]
        if f and not f.endswith(".pdf") and not quote_in(src, f, r["evidence_quote"]):
            raise ValueError(f"alphaevolve evidence quote not found: {r}")
    selected = {"6.5", "6.7", "6.48", "6.49", "6.50"}
    rows = [r for r in rows if r["problem"] in selected and r["year"]]
    rows.sort(key=lambda r: (int(r["year"]), r["quantity"], int(r["step"])))
    xs, ys = events([r["year"] for r in rows])
    # latest dated upstream evidence: "Found by ... in September 2026" (Friedman maxmin)
    latest = []
    for f in sorted((src / "alphaevolve").glob("friedman_*.html")):
        for mon, yr in re.findall(r"Found by [^.]*? in ([A-Z][a-z]+) (\d{4})", page_text(f.read_text())):
            latest.append(f"{yr}-{datetime.strptime(mon, '%B').month:02d}")
    now = max([max(xs)] + ([year_fraction(max(latest))] if latest else []))
    return sidecar(kind="events", better="up",
                   title="AlphaEvolve-adjacent construction records: cumulative steps",
                   subtitle="Cumulative count of events to date", ylabel="Record steps to date", now=now,
                   source_label="arXiv:2506.13131, arXiv:2511.02864, Friedman packing pages and the literature they cite",
                   source_url="https://arxiv.org/abs/2511.02864", series=[("", xs, ys)])


# ------------------------------------------------------------ FrontierMath
FM_STATUS = re.compile(r'<span class="chip (chip-(?:unsolved|solved[a-z-]*)) [^"]*">.*?</span>([^<]+)</span>', re.S)


def frontiermath_status(src: Path) -> dict[str, str]:
    out = {}
    for f in sorted((src / "frontiermath" / "pages").glob("*.html")):
        m = FM_STATUS.search(f.read_text(encoding="utf-8"))
        if not m:
            raise ValueError(f"{f.name}: no status chip")
        out[f.stem] = html.unescape(m.group(2)).strip()
    return out


def frontiermath(src: Path) -> dict:
    status = frontiermath_status(src)
    solved = {s for s, v in status.items() if v.startswith("Solved")}
    unknown = {v for v in status.values()} - {"Unsolved", "Solved (AI)", "Solved (human)", "Solved (human + AI)"}
    if unknown:
        raise ValueError(f"unrecognised status chips {unknown}")
    ann = {r["slug"]: r for r in read_annotations(src, "frontiermath_solve_dates.csv")}
    if solved != set(ann):
        raise ValueError(f"solved pages without annotation: {solved - set(ann)}; "
                         f"annotations for unsolved pages: {set(ann) - solved}")
    dates = []
    for slug, r in ann.items():
        if r["evidence_quote"] and not quote_in(src, r["evidence_file"], r["evidence_quote"]):
            raise ValueError(f"frontiermath quote not found: {slug}")
        if not r["date"]:
            continue
        m = re.search(r"/status/(\d+)", r["evidence_quote"])
        if m:  # X/Twitter snowflake id -> UTC date
            ms = (int(m.group(1)) >> 22) + 1288834974657
            got = datetime.fromtimestamp(ms / 1000, timezone.utc).date().isoformat()
            if got != r["date"]:
                raise ValueError(f"{slug}: snowflake date {got} != {r['date']}")
        dates.append(r["date"])
    xs, ys = events(sorted(dates))
    return sidecar(kind="events", better="up", title="FrontierMath Open Problems",
                   subtitle="Cumulative dated solution events; undated solves omitted",
                   ylabel="Problems marked solved", now=max(xs), source_label="epoch.ai problem pages",
                   source_url="https://epoch.ai/frontiermath/open-problems", series=[("", xs, ys)])


# ------------------------------------------------------------ optimization constants
SIDES = {"## known upper bounds": "upper", "## known lower bounds": "lower"}


def _cells(line):
    body = line.strip()
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") else body
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


def _is_data_row(line):
    if not line.startswith("|"):
        return False
    parts = _cells(line)
    first = parts[0]
    if len(parts) > 1 and parts[1] == "Reference":
        return False
    return bool(first) and not first.startswith("Bound") and not set(first) <= set("-: ")


def _number(text):
    text = re.sub(r"\(exact[^)]*\)", "", text)
    text = re.sub(r"\([^)]*\*?\)\s*$", "", text) if text.count("$") > 2 else text
    text = text.replace("{,}", "").replace("\\,", "").replace("\\!", "")
    text = re.split(r"\\approx|≈|=", text)[-1]
    text = re.sub(r"\\dots|\\ldots|\\cdots|\.\.\.|…", "", text)
    text = re.sub(r"\([a-z ]+\)\s*$", "", text)
    text = text.replace("$", "").replace("\\*", "").replace("^*", "").replace("*", "")
    text = re.sub(r"\s*\^\s*", "^", text)
    text = re.sub(r"\\(?:mathbf|textbf)\{([^}]*)\}", r"\1", text)
    text = text.replace("\\le", "").replace("\\ge", "")
    text = text.strip().lstrip("<>≤≥ ").strip()
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    sci = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(?:\\times|\\cdot|×|·)\s*10\^\{?(-?\d+)\}?", text)
    if sci:
        return float(sci.group(1)) * 10 ** int(sci.group(2))
    power = re.fullmatch(r"10\^\{?(-?\d+(?:\.\d+)?)\}?", text)
    if power:
        return 10 ** float(power.group(1))
    frac = re.fullmatch(r"(-?\d+)\s*/\s*(\d+)", text)
    if frac:
        return int(frac.group(1)) / int(frac.group(2))
    frac = re.fullmatch(r"\\frac\{(-?\d+)\}\{(\d+)\}", text)
    if frac:
        return int(frac.group(1)) / int(frac.group(2))
    text = re.split(r"\s*<\s*", text)[0]
    plain = re.fullmatch(r"-?\d+(?:\.\d+)?", text)
    return float(plain.group(0)) if plain else None


def _strict(bound, side):
    t = bound.replace("$", "").strip()
    return t.startswith(("<", "\\lt")) if side == "upper" else t.startswith((">", "\\gt"))


def _references(lines):
    entries, in_refs = {}, False
    for line in lines:
        if line.startswith("## "):
            in_refs = line.strip().lower() == "## references"
            continue
        m = re.match(r"\s*-\s*\[([^\]]+)\]\s*(.*)", line) if in_refs else None
        if m:
            entries[m.group(1)] = m.group(2)
    return entries


def _citation_key(ref):
    m = re.search(r"\[+([^\[\]]+)\]", ref)
    return m.group(1) if m else ref.strip()


def _citation_year(key, ref, entry, as_of_year):
    for text in (key, ref, entry):
        m = re.search(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", text)
        if m:
            return m.group(1)
    m = re.search(r"(?<!\d)(\d\d)[a-z]?$", key)
    if m:
        two = int(m.group(1))
        return str(2000 + two if two <= as_of_year % 100 else 1900 + two)
    return ""


def optimization_rows(src: Path) -> tuple[list[dict], str]:
    meta = next(e for e in json.loads((src / "sources.json").read_text())
                if e["filename"] == "optimization/constants.tar.gz")
    commit_date = meta["commit_date"][:10]
    as_of_year = int(commit_date[:4])
    rows = []
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress((src / "optimization/constants.tar.gz").read_bytes()))) as tar:
        members = sorted((m for m in tar.getmembers() if m.name.endswith(".md")),
                         key=lambda m: m.name.removeprefix("constants/").removesuffix(".md"))
        for mem in members:
            page = mem.name.removeprefix("constants/").removesuffix(".md")
            lines = tar.extractfile(mem).read().decode("utf-8").splitlines()
            refs = _references(lines)
            side, best, index = "", None, 0
            for line in lines:
                if line.startswith("## "):
                    side = SIDES.get(line.strip().lower(), "")
                    best, index = None, 0
                    continue
                if not side or not _is_data_row(line):
                    continue
                parts = _cells(line) + ["", ""]
                bound, ref = parts[0], parts[1]
                key = _citation_key(ref)
                value = _number(bound)
                if index == 0:
                    status, best = "initial", value
                elif value is None or best is None:
                    status = "assumed"
                    best = value if value is not None else best
                elif ((value < best) if side == "upper" else (value > best)) or (
                        value == best and _strict(bound, side)):
                    status, best = "yes", value
                else:
                    status = "no"
                rows.append({"constant": page, "side": side, "row": index, "is_record": status,
                             "year": _citation_year(key, ref, refs.get(key, ""), as_of_year)})
                index += 1
    return rows, commit_date


def optimization(src: Path) -> dict:
    rows, commit_date = optimization_rows(src)
    steps = sorted((r for r in rows if r["is_record"] in ("yes", "assumed") and r["year"]),
                   key=lambda r: (int(r["year"]), r["constant"], r["side"], r["row"]))
    xs, ys = events([r["year"] for r in steps])
    return sidecar(kind="events", better="up", title="Optimization constants: cumulative record steps",
                   subtitle="Cumulative count of events to date", ylabel="Record steps to date",
                   now=max(year_fraction(commit_date), max(xs)),
                   source_label="teorth/optimizationproblems constants/*.md bound tables",
                   source_url="https://github.com/teorth/optimizationproblems", series=[("", xs, ys)])


# ------------------------------------------------------------ periodic counts
def arxiv(src: Path) -> dict:
    with open(src / "arxiv" / "get_monthly_submissions.csv", encoding="utf-8") as fh:
        rows = [(r["month"][:7], int(r["submissions"])) for r in csv.DictReader(fh)]
    got = retrieved(src, "arxiv/get_monthly_submissions.csv")
    now = min(period_bounds(rows[-1][0])[1], year_fraction(got.isoformat()))
    xs, ys = counts([m for m, _ in rows], [n / 1e6 for _, n in rows], now)
    return sidecar(kind="counts", better="up", title="arXiv submissions: cumulative",
                   subtitle="Cumulative count of events to date", ylabel="Submissions to date, millions",
                   now=now, source_label="arxiv.org/stats monthly submissions download",
                   source_url="https://arxiv.org/stats/monthly_submissions", series=[("", xs, ys)])


def crossref(src: Path) -> dict:
    rows = []
    for f in sorted((src / "crossref").glob("works_created_*.json")):
        y = re.search(r"(\d{4})", f.name).group(1)
        rows.append((y, json.loads(f.read_text())["message"]["total-results"]))
    got = retrieved(src, f"crossref/works_created_{rows[-1][0]}.json")
    now = min(period_bounds(rows[-1][0])[1], year_fraction(got.isoformat()))
    xs, ys = counts([y for y, _ in rows], [n / 1e6 for _, n in rows], now)
    return sidecar(kind="counts", better="up", title="Crossref DOI records: cumulative",
                   subtitle="Cumulative count of events to date", ylabel="DOI records to date, millions",
                   now=now, source_label="Crossref REST API, works by created (deposit) date",
                   source_url="https://api.crossref.org/works", series=[("", xs, ys)])


def github(src: Path) -> dict:
    sums: dict[str, int] = {}
    with open(src / "github" / "git_pushes.csv", encoding="utf-8") as fh:
        for rec in csv.DictReader(fh):
            if (rec.get("iso2_code") or rec.get("iso2")) == "EU":
                continue  # EU aggregate row would double-count member states
            q = f"{rec['year']}-Q{rec['quarter']}"
            sums[q] = sums.get(q, 0) + int(rec["git_pushes"])
    quarters = sorted(sums)
    got = retrieved(src, "github/git_pushes.csv")
    now = min(period_bounds(quarters[-1])[1], year_fraction(got.isoformat()))
    xs, ys = counts(quarters, [sums[q] / 1e9 for q in quarters], now)
    return sidecar(kind="counts", better="up", title="Git pushes to GitHub: cumulative",
                   subtitle="Cumulative count of events to date", ylabel="Git pushes to date, billions",
                   now=now, source_label="github/innovationgraph git_pushes.csv, summed over economies (EU row excluded)",
                   source_url="https://github.com/github/innovationgraph", series=[("", xs, ys)])


BUILDERS = {
    "algorithms-cvrplib": cvrplib, "algorithms-enwik9": enwik9, "algorithms-miplib": miplib,
    "algorithms-stockfish": stockfish, "math-alphaevolve-records": alphaevolve,
    "math-frontiermath-open": frontiermath, "math-optimization-constants": optimization,
    "output-arxiv": arxiv, "output-crossref": crossref, "output-github-pushes": github,
}


def derive(src: Path) -> dict[str, object]:
    src = Path(src)
    return {slug: BUILDERS[slug](src) for slug in SLUGS}


# ------------------------------------------------------------ comparison
def _compare(slug: str, new: dict, old: dict) -> str:
    out = []
    for key in ("series", "tentative"):
        if key not in new and key not in old:
            continue
        a = (old.get(key) or [{"x": [], "y": []}])[0]
        b = (new.get(key) or [{"x": [], "y": []}])[0]
        oa = dict(zip(a["x"], a["y"])) if key else {}
        pa, pb = list(zip(a["x"], a["y"])), list(zip(b["x"], b["y"]))
        common = [(x, y, yb) for (x, y), (xb, yb) in zip(pa, pb) if abs(x - xb) < 1e-9]
        same_prefix = 0
        for (x, y), (xb, yb) in zip(pa, pb):
            if abs(x - xb) > 1e-9:
                break
            same_prefix += 1
        dabs = max((abs(y - yb) for _, y, yb in common), default=0.0)
        drel = max((abs(y - yb) / abs(y) for _, y, yb in common if y), default=0.0)
        out.append(f"  {key}: vendored {len(pa)} pts (last x={pa[-1][0] if pa else None}, y={pa[-1][1] if pa else None}); "
                   f"derived {len(pb)} pts (last x={pb[-1][0] if pb else None}, y={pb[-1][1] if pb else None})\n"
                   f"    identical-x prefix {same_prefix}; over positionally matched x: max abs diff {dabs:.6g}, "
                   f"max rel diff {drel:.3g}")
    out.append(f"  now: vendored {old.get('now')} derived {new.get('now')}")
    return "\n".join(out)


if __name__ == "__main__":
    here = Path(__file__).resolve().parents[1]
    result = derive(here / "sources" / "upstream" / "records")
    for slug in SLUGS:
        old = json.loads((here / "sources" / f"{slug}.json").read_text())
        print(f"== {slug}")
        print(_compare(slug, result[slug], old))
