#!/usr/bin/env python3
"""forecast-skill, group `other`: sport, elections, epidemiology and medicine / clinical-ML
series, rebuilt offline from the files archived in sources/upstream/other/ by
acquisition/other/fetch.py.

derive(src) -> {slug: series object}, each object in the same structure as the entries
of the `DATA.series` list embedded in sources/forecast_skill.html: the descriptive
metadata (title, caveats, preTrend, ... copied verbatim from that page, in SERIES_META
below) plus `points`, a list of {credit, fitted, label, t, url, y} whose y values are
computed here from the upstream files:

  sport-football-odds-brier / -closing-brier  football-data.co.uk season CSVs (B365 / Pinnacle closing odds)
  sport-nba-brier       FiveThirtyEight nba_elo.csv (Wayback) if archived, else the 1946-47..2014-15
                        seasons from FiveThirtyEight's GitHub nbaallelo.csv
  sport-nfl-brier       FiveThirtyEight nfl_elo.csv (Wayback)        -- only if archived
  sport-spi-brier       FiveThirtyEight spi_matches.csv (Wayback)    -- only if archived
  elec-generic-ballot, elec-sengov-polling-avg   538 raw_polls.csv (+ 2026: Wikipedia/Green Papers, Pew)
  elec-polling-error-us / -world                 Jennings & Wlezien replication data (Fig. 2 do-file logic)
  elec-us-pres-gallup / -rcp                     American Presidency Project table (+ Wikipedia for RCP 2020)
  elec-us-pres-aapor                             transcription of the AAPOR 2020 task-force report
  epi-covid-relwis-1wk / -4wk                    forecast-eval score cards
  med-physionet2012-auc-all                      pwc-archive evaluation-tables (PhysioNet 2012 entry)
  other med-*                                    transcriptions.csv (paper tables / abstracts; each value
                                                 checked against the document text by fetch.py verify)

Stdlib only. A slug whose upstream file is missing (fetch failed) is left out of the result.
"""
from __future__ import annotations

import collections
import copy
import csv
import datetime as dt
import gzip
import html
import io
import json
import math
import pathlib
import re
from html.parser import HTMLParser

# Rows after this period are shown but not used in fits (splices from a different estimator).
VALID_THROUGH = {"elec-generic-ballot": 2022, "elec-sengov-polling-avg": 2022}


# --------------------------------------------------------------------------- helpers
def year_fraction(value: str) -> float:
    parts = [int(p) for p in str(value).strip().split("-")]
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        return parts[0] + (parts[1] - 0.5) / 12
    day = dt.date(*parts[:3])
    return day.year + (day.timetuple().tm_yday - 1) / 365.25


def _r(x: float, nd: int) -> float | int:
    v = round(x, nd)
    return int(v) if v == int(v) else v


def pt(slug: str, date: str, y: float, label: str, url: str, credit: str = "human") -> dict:
    t = year_fraction(date)
    vt = VALID_THROUGH.get(slug)
    fitted = not (vt is not None and t > vt + 0.999)
    return {"credit": credit, "fitted": fitted, "label": label, "t": _r(t, 4), "url": url, "y": _r(y, 8)}


def _csv(path: pathlib.Path) -> list[dict]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    return list(csv.DictReader(io.StringIO(text)))


def _csv_gz(path: pathlib.Path) -> list[dict]:
    return list(csv.DictReader(io.StringIO(gzip.decompress(path.read_bytes()).decode("utf-8"))))


def _decimals(s: str) -> int:
    s = s.strip()
    return len(s.split(".")[1]) if "." in s else 0


def _season(y: int) -> str:
    return f"{y}-{(y + 1) % 100:02d} season"


# --------------------------------------------------------------------------- sport
FD_URL = "https://www.football-data.co.uk/data.php"
FD_LEAGUES = ["E0", "D1", "I1", "SP1", "F1"]
FD_MIN_COVERAGE = 0.9  # a season is used only if >= 90% of its played matches have the odds columns
FD_MIN_MATCHES = 1700  # ...and only once it is complete (big five play 1,723-1,826 matches a season)


def _brier3(odds: list[float], res: str) -> float:
    inv = [1 / o for o in odds]
    s = sum(inv)
    p = [v / s for v in inv]
    return sum((pi - (1.0 if res == k else 0.0)) ** 2 for pi, k in zip(p, "HDA"))


def football(src: pathlib.Path, slug: str, cols: tuple[str, str, str], start: int) -> list[dict]:
    # One row per played match of every archived big-five season file (reduced by fetch.py).
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in _csv_gz(src / "football-data" / "big5_season_files_reduced.csv.gz"):
        by[x["season"]][x["league"]].append(x)
    out = []
    for code in sorted(by, key=lambda c: int("20" + c[:2])):
        y = int("20" + code[:2])
        if y < start or set(by[code]) != set(FD_LEAGUES):
            continue
        scores, played = [], 0
        for lg in FD_LEAGUES:
            for x in by[code][lg]:
                res = (x.get("FTR") or "").strip()
                if res not in ("H", "D", "A"):
                    continue
                played += 1
                try:
                    o = [float(x[c]) for c in cols]  # empty string -> ValueError
                except (KeyError, ValueError, TypeError):
                    continue
                if min(o) <= 0:
                    continue
                scores.append(_brier3(o, res))
        if played < FD_MIN_MATCHES or len(scores) < FD_MIN_COVERAGE * played:
            continue
        out.append(pt(slug, str(y), round(sum(scores) / len(scores), 5), _season(y), FD_URL))
    return out


NBA_WB = "https://web.archive.org/web/2023id_/https://projects.fivethirtyeight.com/nba-model/nba_elo.csv"
NBA_GH = "https://raw.githubusercontent.com/fivethirtyeight/data/master/nba-elo/nbaallelo.csv"
NFL_WB = "https://web.archive.org/web/2024id_/https://projects.fivethirtyeight.com/nfl-api/nfl_elo.csv"
SPI_WB = "https://web.archive.org/web/2024id_/https://projects.fivethirtyeight.com/soccer-api/club/spi_matches.csv"


def _elo_brier(rows: list[dict], season_key: str) -> dict[int, list[float]]:
    """Two-outcome Brier 2*(elo_prob1 - home_win)^2, ties = 0.5, by season (nba_elo / nfl_elo layout)."""
    s = collections.defaultdict(list)
    for x in rows:
        try:
            p = float(x["elo_prob1"])
            a, b = float(x["score1"]), float(x["score2"])
        except (KeyError, ValueError):
            continue  # unplayed games have no score
        o = 1.0 if a > b else 0.0 if a < b else 0.5
        s[int(x[season_key])].append(2 * (p - o) ** 2)
    return s


def nba(src: pathlib.Path) -> list[dict]:
    slug = "sport-nba-brier"
    wb = src / "fte" / "nba_elo.csv"
    if wb.exists():
        s = _elo_brier(_csv(wb), "season")
        return [pt(slug, str(y), round(sum(v) / len(v), 5), _season(y - 1), NBA_WB) for y, v in sorted(s.items())]
    s = collections.defaultdict(list)
    for x in _csv_gz(src / "fte" / "nbaallelo_reduced.csv.gz"):  # one row per game (_iscopy == 0)
        p = float(x["forecast"])
        o = 1.0 if x["game_result"] == "W" else 0.0
        s[int(x["year_id"])].append(2 * (p - o) ** 2)
    return [pt(slug, str(y), round(sum(v) / len(v), 5), _season(y - 1), NBA_GH) for y, v in sorted(s.items())]


def nfl(src: pathlib.Path) -> list[dict] | None:
    f = src / "fte" / "nfl_elo.csv"
    if not f.exists():
        return None
    s = _elo_brier(_csv(f), "season")
    return [pt("sport-nfl-brier", str(y), round(sum(v) / len(v), 5), f"{y} season", NFL_WB) for y, v in sorted(s.items())]


SPI_LEAGUES = {"Barclays Premier League", "German Bundesliga", "Italy Serie A", "Spanish Primera Division", "French Ligue 1"}


def spi(src: pathlib.Path) -> list[dict] | None:
    f = src / "fte" / "spi_matches.csv"
    if not f.exists():
        return None
    s = collections.defaultdict(list)
    for x in _csv(f):
        if x.get("league") not in SPI_LEAGUES:
            continue
        try:
            p = [float(x["prob1"]), float(x["probtie"]), float(x["prob2"])]
            a, b = float(x["score1"]), float(x["score2"])
        except (KeyError, ValueError):
            continue
        res = "H" if a > b else "A" if a < b else "D"
        s[int(x["season"])].append(sum((pi - (1.0 if res == k else 0.0)) ** 2 for pi, k in zip(p, "HDA")))
    # The archived file stops in Dec 2023, so only complete seasons (>= 1,700 matches) are kept.
    return [pt("sport-spi-brier", str(y), round(sum(v) / len(v), 5), _season(y), SPI_WB)
            for y, v in sorted(s.items()) if len(v) >= FD_MIN_MATCHES]


# --------------------------------------------------------------------------- elections
RAW_POLLS = "https://raw.githubusercontent.com/fivethirtyeight/data/master/pollster-ratings/raw_polls.csv"
PEW = "https://www.pewresearch.org/short-reads/2026/11/12/a-first-look-at-polling-performance-in-2026/"
WP_HOUSE = "https://en.wikipedia.org/wiki/2026_United_States_House_of_Representatives_elections"


def _cycle_label(y: int) -> str:
    return f"{y} {'presidential year' if y % 4 == 0 else 'midterm'}"


def _late(rows: list[dict]) -> list[dict]:
    return [x for x in rows if int(x["time_to_election"]) <= 21]


def generic_ballot(src: pathlib.Path) -> list[dict]:
    slug = "elec-generic-ballot"
    rows = [x for x in _late(_csv_gz(src / "polls" / "raw_polls_reduced.csv.gz")) if x["type_simple"] == "House-G-US"]
    out = []
    for cyc in sorted({int(x["cycle"]) for x in rows}):
        xs = [x for x in rows if int(x["cycle"]) == cyc]
        assert all(x["cand1_party"] == "DEM" and x["cand2_party"] == "REP" for x in xs)
        mp = sum(float(x["margin_poll"]) for x in xs) / len(xs)
        ma = float(xs[0]["margin_actual"])
        out.append(pt(slug, str(cyc), round(abs(mp - ma), 2), _cycle_label(cyc), RAW_POLLS))
    # 2026: RealClearPolitics final generic-ballot average (Wikipedia aggregate table) vs the
    # unofficial national House vote (The Green Papers nationwide overview).
    rcp = _rcp_generic_2026(src)
    gp = _greenpapers_margin(src)
    if rcp is not None and gp is not None:
        out.append(pt(slug, "2026", round(abs(rcp - gp), 1), "2026 midterm", WP_HOUSE))
    return out


def _rcp_generic_2026(src: pathlib.Path) -> float | None:
    p = src / "polls" / "wikipedia_2026_us_house_elections.wiki"
    if not p.exists():
        return None
    t = p.read_text()
    block = t[t.index("[[RealClearPolitics]]", t.index('<section begin="GenericBallotAgg"') if '<section begin="GenericBallotAgg"' in t else 0):]
    block = block[: block.index("|-")]
    pcts = re.findall(r"([0-9.]+)%", block)  # Republicans, Democrats, Other, margin
    rep, dem = float(pcts[0]), float(pcts[1])
    return dem - rep


def _greenpapers_margin(src: pathlib.Path) -> float | None:
    p = src / "polls" / "greenpapers_G26_house_vote_by_party.html"
    if not p.exists():
        return None
    t = html.unescape(re.sub(r"<[^>]+>", " ", p.read_text(errors="replace")))
    t = re.sub(r"\s+", " ", t)
    ov = t[t.index("Nationwide Overview"):t.index("Nationwide Party Details")]
    dem = int(re.search(r"Democratic \d+ \d+ [0-9.]+% ([0-9,]+) ", ov).group(1).replace(",", ""))
    rep = int(re.search(r"Republican \d+ \d+ [0-9.]+% ([0-9,]+) ", ov).group(1).replace(",", ""))
    total = int(re.search(r"listings [0-9,]+ \d+ 100\.00% ([0-9,]+) ", ov).group(1).replace(",", ""))
    return 100.0 * (dem - rep) / total


class _Table(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self._row, self._cell, self._in = [], None, None, 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self._row.append(re.sub(r"\s+", " ", "".join(self._cell)).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.tables[-1].append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def _tables(path: pathlib.Path) -> list[list[list[str]]]:
    p = _Table()
    p.feed(path.read_text(errors="replace"))
    return p.tables


def sengov(src: pathlib.Path) -> list[dict]:
    slug = "elec-sengov-polling-avg"
    races = collections.defaultdict(list)
    for x in _late(_csv_gz(src / "polls" / "raw_polls_reduced.csv.gz")):
        if x["type_simple"] not in ("Sen-G", "Gov-G"):
            continue
        if x["cand1_party"] != "DEM" or x["cand2_party"] != "REP":
            continue
        if x["electiondate"][5:7] != "11" or int(x["cycle"]) % 2:
            continue  # November general elections of even-year cycles only
        races[x["race_id"]].append(x)
    by = collections.defaultdict(list)
    for xs in races.values():
        if len(xs) < 3:
            continue
        e = sum(float(x["margin_poll"]) for x in xs) / len(xs) - float(xs[0]["margin_actual"])
        by[int(xs[0]["cycle"])].append(abs(e))
    out = [pt(slug, str(c), round(sum(v) / len(v), 2), _cycle_label(c), RAW_POLLS) for c, v in sorted(by.items())]
    p = src / "polls" / "pew_first_look_polling_2026.html"
    if p.exists():
        rows = next(t for t in _tables(p) if t and t[0][:4] == ["Race", "Office", "Direction", "Error"])
        errs = [abs(float(r[3])) for r in rows[1:] if r[1] in ("U.S. Senate", "Governor")]
        out.append(pt(slug, "2026", round(sum(errs) / len(errs), 2), "2026 midterm", PEW))
    return out


JW_URL = "https://doi.org/10.7910/DVN/8421DX"


def _jw(src: pathlib.Path, only_us_pres: bool) -> dict[int, tuple[float, int, int, int]]:
    """Jennings & Wlezien Fig. 2 'ABSOLUTE ERROR' block: polls 1-7 days out (already applied in
    the archived extract), Japan (countryid 20) dropped, mae=|vote_-poll_| averaged within
    country x election x elecdate x party, then across party-elections by year(elecdate)."""
    f = src / "polls" / "jw" / "LONG_MI_NATURE_20180111_final_week.tsv.gz"
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(f.read_bytes()).decode()), delimiter="\t"))
    g = collections.defaultdict(list)
    for r in rows:
        if float(r["countryid"]) == 20:
            continue
        if only_us_pres and not (r["country"] == "United States" and r["election"] == "Presidential"):
            continue
        if r["poll_"] == "" or r["vote_"] == "":
            continue
        g[(r["countryid"], r["election"], r["elecdate"], r["partyid"])].append(abs(float(r["vote_"]) - float(r["poll_"])))
    yr = collections.defaultdict(list)
    el, co = collections.defaultdict(set), collections.defaultdict(set)
    for k, v in g.items():
        y = int(k[2][:4])
        yr[y].append(sum(v) / len(v))
        el[y].add((k[0], k[2]))  # an "election" in the label = country x election date
        co[y].add(k[0])
    return {y: (sum(v) / len(v), len(v), len(el[y]), len(co[y])) for y, v in sorted(yr.items())}


def polling_world(src):
    return [pt("elec-polling-error-world", str(y), round(m, 3), f"{e} election(s), {c} country/countries", JW_URL)
            for y, (m, n, e, c) in _jw(src, False).items()]


def polling_us(src):
    return [pt("elec-polling-error-us", str(y), round(m, 3), f"{y} US presidential, {n} candidates", JW_URL)
            for y, (m, n, e, c) in _jw(src, True).items()]


UCSB = "https://www.presidency.ucsb.edu/statistics/data/election-year-presidential-preferences"
WP_OPPRES = "https://en.wikipedia.org/wiki/Opinion_polling_for_United_States_presidential_elections"
# Democratic and Republican nominee per year as named in the UCSB table (third parties excluded).
NOMINEES = {
    1936: ("Franklin D. Roosevelt", "Alfred M. Landon"), 1940: ("Franklin D. Roosevelt", "Wendell L. Willkie"),
    1944: ("Franklin D. Roosevelt", "Thomas E. Dewey"), 1948: ("Harry S. Truman", "Thomas E. Dewey"),
    1952: ("Adlai Stevenson", "Dwight Eisenhower"), 1956: ("Adlai Stevenson", "Dwight Eisenhower"),
    1960: ("John F. Kennedy", "Richard Nixon"), 1964: ("Lyndon B. Johnson", "Barry Goldwater"),
    1968: ("Hubert H. Humphrey", "Richard Nixon"), 1972: ("George McGovern", "Richard Nixon"),
    1976: ("Jimmy Carter", "Gerald Ford"), 1980: ("Jimmy Carter", "Ronald Reagan"),
    1984: ("Walter F. Mondale", "Ronald Reagan"), 1988: ("Michael Dukakis", "George Bush"),
    1992: ("William J. Clinton", "George Bush"), 1996: ("William J. Clinton", "Robert Dole"),
    2000: ("Albert Gore, Jr.", "George W. Bush"), 2004: ("John F. Kerry", "George W. Bush"),
    2008: ("Barack Obama", "John McCain"), 2012: ("Barack Obama", "Mitt Romney"),
    2016: ("Hillary Clinton", "Donald Trump"), 2020: ("Joseph Biden", "Donald Trump"),
    2024: ("Kamala Harris", "Donald Trump"),
}


def _ucsb(src: pathlib.Path) -> dict[str, dict[int, dict[str, tuple[str, str]]]]:
    """{'rcp'|'gallup': {year: {nominee: (poll, result)}}} as printed (strings)."""
    out = {}
    for tab in _tables(src / "polls" / "ucsb_election_year_presidential_preferences.html"):
        if not tab or tab[0][:2] != ["Year", "Nominees"]:
            continue
        key = "gallup" if tab[0][2] == "Final Estimate" else "rcp"
        d, year = {}, None
        for r in tab[1:]:
            cells = [c for c in r]
            if len(cells) >= 5 and re.fullmatch(r"\d{4}", cells[0]):
                year, cells = int(cells[0]), cells[1:]
            elif len(cells) >= 5 and cells[0] == "":
                cells = cells[1:]
            if year is None or len(cells) < 3:
                continue
            d.setdefault(year, {})[cells[0]] = (cells[1], cells[2])
        out[key] = d
    return out


def _g(s: str) -> str:
    return f"{float(s):g}"


def gallup(src):
    out = []
    for y, d in sorted(_ucsb(src)["gallup"].items()):
        dem, rep = NOMINEES[y]
        (pd_, rd), (pr, rr) = d[dem], d[rep]
        err = abs((float(pd_) - float(pr)) - (float(rd) - float(rr)))
        lab = f"{y}: Gallup final estimate {_g(pd_)}-{_g(pr)}, result {_g(rd)}-{_g(rr)}"
        out.append(pt("elec-us-pres-gallup", str(y), round(err, 1), lab, UCSB))
    return out


def _wiki_rcp_2020(src: pathlib.Path) -> tuple[float, float, float, float]:
    t = (src / "polls" / "wikipedia_opinion_polling_for_us_presidential_elections.wiki").read_text()
    sec = t[t.index("|+[[2020 United States presidential election|2020]]"):]
    sec = sec[: sec.index("|}")]
    m = re.search(r"\|November\s*\n\|([0-9.]+)%\s*\n\|([0-9.]+)%", sec)
    a = re.search(r"\|Actual result\s*\n\|([0-9.]+)%\s*\n\|([0-9.]+)%", sec)
    return float(m.group(1)), float(m.group(2)), float(a.group(1)), float(a.group(2))


def rcp(src):
    out = []
    for y, d in sorted(_ucsb(src)["rcp"].items()):
        dem, rep = NOMINEES[y]
        url = UCSB
        if y == 2020:
            # The UCSB table prints RCP's final Trump average as 46.9, identical to his vote share;
            # Wikipedia's compilation of the RCP 2020 average (51-44) is used instead.
            pd_, pr, rd, rr = _wiki_rcp_2020(src)
            url = WP_OPPRES
        else:
            pd_, pr, rd, rr = (float(d[dem][0]), float(d[rep][0]), float(d[dem][1]), float(d[rep][1]))
        err = abs((pd_ - pr) - (rd - rr))
        out.append(pt("elec-us-pres-rcp", str(y), round(err + 1e-9, 1), f"{y} RCP final national average", url))
    return out


# --------------------------------------------------------------------------- epidemiology
SCORE_CARDS = "https://forecast-eval.s3.us-east-2.amazonaws.com/score_cards_nation_deaths.csv.gz"


def covid(src: pathlib.Path, ahead: str) -> list[dict]:
    """Quarterly mean WIS of COVIDhub-ensemble / mean WIS of COVIDhub-baseline over target weeks
    (target_end_date) where both models were scored, US national incident deaths."""
    E, B = "COVIDhub-ensemble", "COVIDhub-baseline"
    f = src / "epi" / "score_cards_nation_deaths.csv.gz"
    d = collections.defaultdict(dict)
    for x in csv.DictReader(io.StringIO(gzip.decompress(f.read_bytes()).decode())):
        if x["ahead"] == ahead and x["forecaster"] in (E, B) and x["wis"] not in ("", "NA"):
            d[x["target_end_date"]][x["forecaster"]] = float(x["wis"])
    q = collections.defaultdict(lambda: ([], []))
    for ted, v in sorted(d.items()):
        if E in v and B in v:
            k = (int(ted[:4]), (int(ted[5:7]) - 1) // 3 + 1)
            q[k][0].append(v[E])
            q[k][1].append(v[B])
    slug = f"epi-covid-relwis-{ahead}wk"
    return [pt(slug, f"{y}-{3 * (qq - 1) + 1:02d}", round((sum(e) / len(e)) / (sum(b) / len(b)), 4), f"{y}Q{qq}",
               SCORE_CARDS) for (y, qq), (e, b) in sorted(q.items())]


# --------------------------------------------------------------------------- medicine / clinical ML
PWC_URL = "https://huggingface.co/datasets/pwc-archive/evaluation-tables"
PWC_LABELS = {  # (model_name, paper_url) -> label; disambiguates reruns reported in Horn et al.
    ("GRU-D", "https://arxiv.org/abs/1909.12064v3"): "GRU-D (rerun by Horn et al.)",
    ("Transformer", "https://arxiv.org/abs/1909.12064v3"): "Transformer (Horn et al.)",
    ("IP-Nets", "https://arxiv.org/abs/1909.12064v3"): "IP-Nets (rerun by Horn et al.)",
    ("GRU-Simple", "https://arxiv.org/abs/1909.12064v3"): "GRU-Simple (Horn et al.)",
    ("Phased-LSTM", "https://arxiv.org/abs/1909.12064v3"): "Phased-LSTM (Horn et al.)",
    ("Latent ODE (ODE enc", "https://arxiv.org/abs/1907.03907v1"): "Latent ODE (ODE enc)",
}


def physionet_pwc(src: pathlib.Path) -> list[dict]:
    """Leaderboard rows with an 'AUC' (percent) value and a paper date; y = 1 - AUC."""
    d = json.loads((src / "pwc" / "time-series-classification_physionet-challenge-2012.json").read_text())
    out = []
    for r in d["sota"]["rows"]:
        auc = r.get("metrics", {}).get("AUC")
        if not auc or not r.get("paper_date"):
            continue
        s = auc.rstrip("%")
        y = round(1 - float(s) / 100, _decimals(s) + 2)
        lab = PWC_LABELS.get((r["model_name"], r.get("paper_url")), r["model_name"])
        out.append(pt("med-physionet2012-auc-all", r["paper_date"], y, lab, PWC_URL, credit="ai"))
    return out


def transcribed(src: pathlib.Path) -> dict[str, list[dict]]:
    out = collections.defaultdict(list)
    for r in csv.DictReader((src / "transcriptions.csv").open()):
        rep, tf = r["reported"], r["transform"]
        if tf == "one_minus":
            y = round(1 - float(rep), _decimals(rep))
        elif tf == "pct_one_minus":
            y = round(1 - float(rep) / 100, _decimals(rep) + 2)
        elif tf == "ratio_minus_one":
            a, b = (float(v) for v in rep.split("/"))
            y = round(abs(a / b - 1), 3)
        elif tf == "identity":
            y = float(rep)
        else:
            raise ValueError(tf)
        out[r["slug"]].append(pt(r["slug"], r["date"], y, r["label"], r["url"], credit=r["credit"]))
    return out


# --------------------------------------------------------------------------- assembly
def derive(src: pathlib.Path) -> dict[str, object]:
    src = pathlib.Path(src)
    pts: dict[str, list[dict] | None] = {
        "sport-football-odds-brier": football(src, "sport-football-odds-brier", ("B365H", "B365D", "B365A"), 2002),
        "sport-football-closing-brier": football(src, "sport-football-closing-brier", ("PSCH", "PSCD", "PSCA"), 2012),
        "sport-nba-brier": nba(src),
        "sport-nfl-brier": nfl(src),
        "sport-spi-brier": spi(src),
        "elec-generic-ballot": generic_ballot(src),
        "elec-sengov-polling-avg": sengov(src),
        "elec-polling-error-world": polling_world(src),
        "elec-polling-error-us": polling_us(src),
        "elec-us-pres-gallup": gallup(src),
        "elec-us-pres-rcp": rcp(src),
        "epi-covid-relwis-1wk": covid(src, "1"),
        "epi-covid-relwis-4wk": covid(src, "4"),
        "med-physionet2012-auc-all": physionet_pwc(src),
    }
    pts.update(transcribed(src))
    out = {}
    for slug, meta in SERIES_META.items():
        p = pts.get(slug)
        if not p:
            continue  # upstream not archived (see acquisition/other/REPORT.md)
        obj = copy.deepcopy(meta)
        obj["points"] = sorted(p, key=lambda q: q["t"])  # stable: keeps source order within a date
        out[slug] = obj
    return out


# --------------------------------------------------------------------------- comparison
def _vendored() -> dict[str, dict]:
    p = pathlib.Path(__file__).resolve().parents[1] / "sources" / "forecast_skill.html"
    h = p.read_text(encoding="utf-8")
    m = "const DATA = "
    data, _ = json.JSONDecoder().raw_decode(h, h.index(m) + len(m))
    return {s["slug"]: s for s in data["series"]}


def _compare() -> None:
    src = pathlib.Path(__file__).resolve().parents[1] / "sources" / "upstream" / "other"
    new = derive(src)
    old = _vendored()
    print(f"{'slug':34s} {'old':>4s} {'new':>4s} {'match':>5s} {'max|d|':>9s} {'max rel':>8s}  notes")
    for slug in SERIES_META:
        o = old.get(slug, {}).get("points", [])
        if slug not in new:
            print(f"{slug:34s} {len(o):4d} {'-':>4s}  FAILED (no upstream archived)")
            continue
        n = new[slug]["points"]
        ko = collections.defaultdict(list)
        for p in o:
            ko[(round(p["t"], 4), p["label"])].append(p)
        md = mr = 0.0
        matched, meta_diff = 0, 0
        added = []
        for p in n:
            k = (round(p["t"], 4), p["label"])
            if ko.get(k):
                q = ko[k].pop(0)
                matched += 1
                d = abs(p["y"] - q["y"])
                md = max(md, d)
                if q["y"]:
                    mr = max(mr, d / abs(q["y"]))
                if (p["credit"], p["url"], p["fitted"]) != (q["credit"], q["url"], q["fitted"]):
                    meta_diff += 1
            else:
                added.append(p["label"])
        removed = [k[1] for k, v in ko.items() for _ in v]
        note = []
        if added:
            note.append(f"added {len(added)}: {', '.join(added[:4])}{'...' if len(added) > 4 else ''}")
        if removed:
            note.append(f"removed {len(removed)}: {', '.join(removed[:4])}{'...' if len(removed) > 4 else ''}")
        if meta_diff:
            note.append(f"{meta_diff} credit/url/fitted diffs")
        print(f"{slug:34s} {len(o):4d} {len(n):4d} {matched:5d} {md:9.2g} {mr:8.2g}  {'; '.join(note)}")


# --------------------------------------------------------------------------- metadata
# Descriptive metadata copied verbatim from the DATA object of sources/forecast_skill.html
# (text only; no values from it are used).
SERIES_META = {'elec-generic-ballot': {'aiExposure': 'none; conventional surveys and simple averages of them.',
                         'bend': 'None visible; the series is dominated by cycle-to-cycle scatter.',
                         'caveats': ['SPLICE AT 2026. No single source spans 1998-2026. The 1998-2022 rows are '
                                     "computed here from one file (FiveThirtyEight's pollster-ratings raw_polls.csv: "
                                     'every generic-ballot poll with median field date within 21 days of the '
                                     'election, simple unweighted mean, against the House popular-vote margin '
                                     'recorded in the same file). That file was never updated after the 2022 cycle '
                                     'and FiveThirtyEight was closed in March 2025. The 2026 row is the '
                                     'RealClearPolitics final average against the unofficial vote count and is '
                                     'marked confidence low.',
                                     '2024 is missing: no source on either definition was reachable (the '
                                     'FiveThirtyEight file stops at 2022; realclearpolitics.com and '
                                     'realclearpolling.com return HTTP 403 to automated requests, as does the Cook '
                                     'Political Report vote tracker). It was not filled from memory.',
                                     'The series could not be taken back to 1994 or earlier: the FiveThirtyEight '
                                     'database starts in 1998. RealClearPolitics has published final generic-ballot '
                                     'averages for earlier cycles but refuses automated access, and no complete '
                                     'third-party transcription was found.',
                                     '2026 results are unofficial (The Green Papers tally as read on 2026-12-05; '
                                     'certification was not complete and two Louisiana districts go to a runoff). '
                                     'The margin moved from about D+13.5 on 2026-11-11 (Pew) to D+14.1-14.2 by early '
                                     'December as late ballots were counted, so the error grew from 4.7 to about '
                                     '5.3.',
                                     'Not comparable with the presidential series (elec-us-pres-rcp, '
                                     'elec-polling-error-us). A generic-ballot question names parties, not '
                                     'candidates; the House popular vote is distorted by uncontested seats (voters '
                                     'in a district with one major-party candidate cannot express the preference '
                                     'they gave the pollster) and, in 2026, by mid-decade redistricting; and midterm '
                                     'turnout is lower and harder to model. Generic-ballot errors run larger than '
                                     'presidential national-average errors for these reasons (a mean of about 3.1 pp '
                                     'here over 1998-2022, against 1.74 pp for the RCP presidential average '
                                     '2008-2024 in elec-us-pres-rcp).',
                                     'Midterm and presidential-year rows are in one series, labelled; '
                                     'presidential-year generic-ballot polls are fewer and overshadowed by the '
                                     'presidential race.',
                                     'The House popular-vote margins in the FiveThirtyEight file differ by up to '
                                     'about 0.2 pp from other tallies (for example D+8.51 for 2018 against the '
                                     'commonly cited D+8.6).',
                                     'This is the error of an average, not the average error of polls; it is smaller '
                                     'than the mean absolute error of the individual polls in the same file (about '
                                     '2-7 pp by cycle).',
                                     'One observation per cycle; 14 points with this scatter cannot establish a '
                                     'trend or a break.'],
                         'change2026': '2026: 5.3 pp, against a 1998-2022 midterm mean of 3.07 and an all-cycle mean '
                                       'of 3.05; only 2006 (6.34) is larger and 2002 (5.27) is about the same. The '
                                       'direction is new: the polls UNDERSTATED the Democrats by 5.3, where the '
                                       'largest earlier understatement was 1.88 (2008). The 2026 row is unofficial, '
                                       'on a different estimator, and should be read as about 5 pp, not to the '
                                       'decimal.',
                         'domain': 'elections',
                         'forecaster': 'evolving',
                         'forecasterNote': 'Polls and poll averages are produced by a changing set of pollsters '
                                           'whose sampling, weighting and likely-voter methods are revised every '
                                           'cycle.',
                         'frequency': 'per-cycle (every two years)',
                         'group': 'us-generic-ballot',
                         'lastPeriod': '2026',
                         'lead': 'final poll average (polls of the last three weeks before election day)',
                         'preTrend': 'No trend. 1998-2022, 13 cycles: mean absolute error 3.05 pp (midterms 3.07, '
                                     'range 0.33-6.34; presidential years 3.02). OLS slope -0.047 pp per year, '
                                     'indistinguishable from zero. In 9 of the 13 cycles the polls overstated the '
                                     'Democrats.',
                         'scale': 'linear',
                         'seasonal': False,
                         'short': 'House generic ballot',
                         'slug': 'elec-generic-ballot',
                         'subtitle': 'Absolute difference between the Democrat-minus-Republican margin in the final '
                                     'generic-ballot polling average and the Democrat-minus-Republican margin in the '
                                     'national US House popular vote, one row per general-election cycle. 1998-2022: '
                                     "simple mean of the generic-ballot polls in FiveThirtyEight's pollster-ratings "
                                     'database with median field date in the last 21 days, computed here. 2026: '
                                     'RealClearPolitics final average against the unofficial House vote (a different '
                                     "estimator and source; see caveats). Signed error is in each row's note.",
                         'title': 'Generic congressional ballot: error of the final poll average on the margin',
                         'trendQuality': 'regular',
                         'unit': 'percentage points',
                         'upstream': ['https://github.com/fivethirtyeight/data/tree/master/pollster-ratings',
                                      'https://www.pewresearch.org/short-reads/2026/11/12/a-first-look-at-polling-performance-in-2026/',
                                      'https://en.wikipedia.org/wiki/2026_United_States_House_of_Representatives_elections',
                                      'https://www.thegreenpapers.com/G26/HouseVoteByParty.phtml']},
 'elec-polling-error-us': {'aiExposure': 'none - all polls in the window are conventional human-run surveys',
                           'bend': 'None visible, and 2016 is the most accurate year in the series (0.65 pp), not '
                                   'the worst - the famous 2016 miss was in the state polls and in forecast '
                                   'interpretation, not in the national vote-share polls. The two largest errors are '
                                   '1952 (6.25) and 1964 (6.20), both landslides.',
                           'caveats': ["Computed by us from the authors' replication data using their published "
                                       'do-file logic, not transcribed from a printed table.',
                                       '16 observations. Any trend estimate from 16 points with this much '
                                       'year-to-year scatter has very wide uncertainty; treat the slope as '
                                       'indicative only.',
                                       '1936, 1940, 1944, 1948 and 1968 are absent because the dataset holds no poll '
                                       'in the 1-7 day window for them. Omitted rather than interpolated.',
                                       'Error is on candidate vote shares, not on the two-party margin, so it is '
                                       'roughly half the size of the margin errors in the us-presidential group and '
                                       'the two are not interchangeable.',
                                       'Third-party candidates are included in some years (1980, 1992, 1996), which '
                                       'raises the average mechanically because minor-party shares are harder to '
                                       'poll.',
                                       'Errors are correlated within an election, so each year is one observation; '
                                       'the several dozen polls behind each year do not multiply the evidence.',
                                       'The number of national polls per cycle grew from a handful to hundreds over '
                                       'this window, and the industry moved from in-person to telephone to online '
                                       'panels with response rates collapsing from the 1990s.',
                                       'Series ends in 2016; the source data stop there.'],
                           'change2026': '',
                           'domain': 'elections',
                           'forecaster': 'evolving',
                           'forecasterNote': '',
                           'frequency': 'annual',
                           'group': 'polling-error',
                           'lastPeriod': '',
                           'lead': '1-7 days',
                           'preTrend': 'A weak, noisy decline: OLS gives -0.0307 pp per year (-0.31 pp per decade, '
                                       'about -1.1% a year off a mean of 2.90 pp) with r = -0.39 over only 16 '
                                       'elections, which is not distinguishable from flat; the pre-1990 mean is 3.39 '
                                       'pp and the 1990-2016 mean 2.28 pp. A log scale does not help.',
                           'scale': 'linear',
                           'seasonal': False,
                           'short': 'Polls, US final week',
                           'slug': 'elec-polling-error-us',
                           'subtitle': 'Mean absolute error of US national polls fielded 1-7 days before election '
                                       "day, on each major candidate's share of the vote, averaged over the "
                                       'candidates in that election; 16 presidential elections 1952-2016',
                           'title': 'Final-week poll error, US presidential',
                           'trendQuality': 'regular',
                           'unit': 'percentage points',
                           'upstream': ['https://doi.org/10.7910/DVN/8421DX',
                                        'https://doi.org/10.1038/s41562-018-0315-6']},
 'elec-polling-error-world': {'aiExposure': 'none - every poll in this window is a conventional human-run survey; no '
                                            'machine-learning entrant is credited anywhere in the source',
                              'bend': 'None visible. Decade means are 2.57 (1940s), 2.07 (1950s), 2.58 (1960s), 1.58 '
                                      '(1970s), 2.41 (1980s), 1.99 (1990s), 2.05 (2000s), 1.93 (2010s) - the 1970s '
                                      'dip and 1980s rise are composition effects (3-5 countries then, 9-12 now), '
                                      'not a change in accuracy. Eighty years of methodological change leaves the '
                                      'average final-week poll error at about 2 points throughout.',
                              'caveats': ["Values are computed by us from the authors' public replication data using "
                                          'their own published Figure 2 do-file; they are not transcribed from a '
                                          'printed table, because the paper reports the over-time result as a '
                                          'scatter plot and a correlation rather than a year-by-year table.',
                                          'The verification population changes enormously across the series: 1-2 '
                                          'elections in 1-2 countries in the 1940s-1950s against 9-12 elections in '
                                          '8-11 countries per year in the 2010s. Early years are therefore dominated '
                                          'by one or two national poll industries (chiefly the US and UK) and are '
                                          'flagged confidence low.',
                                          'The number of polls per election grew by orders of magnitude, so the '
                                          "'average poll' of 1950 and of 2015 are not the same object; an average "
                                          'over 3 polls and an average over 300 have very different sampling '
                                          'properties even if the underlying method is unchanged.',
                                          'Errors are correlated within an election - a single election is '
                                          'effectively one observation, not one per poll - so the effective sample '
                                          'size for any trend test is roughly the 351 elections, not the 30,000+ '
                                          'polls.',
                                          'Japan is dropped because the authors drop it in their own replication '
                                          'code (its party system makes the party-share comparison unreliable).',
                                          'The series mixes presidential and legislative elections and first and '
                                          'later rounds; the authors show presidential polls are somewhat less '
                                          'accurate than parliamentary ones, so year-to-year wobble partly reflects '
                                          'which election types happened that year.',
                                          'Response rates collapsed from the 1990s and the industry moved from '
                                          'face-to-face to telephone to online panels inside this window; the flat '
                                          'error line means those changes roughly cancelled, not that nothing '
                                          'changed.',
                                          'The series stops in 2017 because the replication data stop there; it does '
                                          'not contain 2016 US state polls, 2020 or 2024.'],
                              'change2026': '',
                              'domain': 'elections',
                              'forecaster': 'evolving',
                              'forecasterNote': '',
                              'frequency': 'annual',
                              'group': 'polling-error',
                              'lastPeriod': '',
                              'lead': '1-7 days',
                              'preTrend': 'There is essentially no trend: OLS on the 61 annual means gives -0.0056 '
                                          'pp per year (-0.056 pp per decade, about -0.28% a year off a mean of 2.04 '
                                          'pp), and at the party-election level -0.0068 pp per year with r = -0.064 '
                                          'over 763 observations; a log scale does not straighten it because there '
                                          'is no decline to straighten.',
                              'scale': 'linear',
                              'seasonal': False,
                              'short': 'Polls, 45 countries',
                              'slug': 'elec-polling-error-world',
                              'subtitle': 'Mean absolute error of final-week polls (1-7 days before election day) on '
                                          "each party's/candidate's vote share, averaged within party-election then "
                                          'across all party-elections held that year; 351 general elections in 45 '
                                          "countries, 1942-2017 (Japan excluded, as in the authors' own code)",
                              'title': 'Final-week poll error, 45 countries',
                              'trendQuality': 'regular',
                              'unit': 'percentage points',
                              'upstream': ['https://doi.org/10.7910/DVN/8421DX',
                                           'https://doi.org/10.1038/s41562-018-0315-6',
                                           'https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/8421DX']},
 'elec-sengov-polling-avg': {'aiExposure': 'none; conventional surveys and averages of them.',
                             'bend': 'None visible.',
                             'caveats': ['SPLICE AT 2026. The 1998-2022 rows are computed here from '
                                         "FiveThirtyEight's pollster-ratings raw_polls.csv "
                                         '(Democrat-versus-Republican November general elections only, at least '
                                         'three polls with median field date in the last 21 days, simple unweighted '
                                         "mean per race). The 2026 row is from Pew Research Center's 2026-11-12 "
                                         'analysis: 27 races chosen by Pew, averages from three aggregators (which '
                                         'weight and adjust polls), and vote counts as of 2026-11-11. It is marked '
                                         'confidence low.',
                                         "Pew's 2026 results are unofficial and early. Spot checks against "
                                         "Wikipedia's later counts (2026-12-05): Texas Senate is unchanged "
                                         '(aggregator mean D+3.2, result D+12.1, error 8.9), but the Pennsylvania '
                                         'governor error shrinks from -2.2 to about -1.2 as the Democratic margin '
                                         'grew in late counting. Democratic margins generally grew after 2026-11-11, '
                                         'so the final 2026 figure is probably a little HIGHER than the value here.',
                                         "Pew's 27 races are the well-polled, mostly competitive ones; the 1998-2022 "
                                         'rows include every race with three or more late polls (22 to 53 races a '
                                         'cycle), some of them lopsided. Lopsided races can have larger margin '
                                         'errors, which may make the earlier rows a slightly harder test.',
                                         '2024 is missing: the FiveThirtyEight file stops at the 2022 cycle and no '
                                         'source on a matching definition was reachable. Not filled from memory.',
                                         'Errors within a cycle are strongly correlated (they share a national '
                                         'polling miss), so the number of races overstates the independent evidence '
                                         'in each row.',
                                         'Not comparable with the presidential series in this domain: these are '
                                         'state-level margins in down-ballot races, which have fewer polls and '
                                         'larger errors than the national presidential average; midterm cycles have '
                                         'far more governor races than presidential years.',
                                         'Error is on the two-candidate margin (Democrat minus Republican), about '
                                         "twice the size of an error on one candidate's share."],
                             'change2026': '2026: 4.37 pp over 27 races, inside the 1998-2022 range and close to the '
                                           'midterm mean of 4.17 (2022: 4.12; 2018: 3.24). What stands out in 2026 '
                                           'is not the size but the one-sidedness: mean signed error -4.21 (polls '
                                           'understated the Democrats in 26 of 27 races), the mirror image of 2020 '
                                           '(+6.88) and 2016 (+4.86).',
                             'domain': 'elections',
                             'forecaster': 'evolving',
                             'forecasterNote': 'Polls and poll averages are produced by a changing set of pollsters '
                                               'and aggregators whose methods are revised every cycle.',
                             'frequency': 'per-cycle (every two years)',
                             'group': 'us-sengov-polling',
                             'lastPeriod': '2026',
                             'lead': 'final poll average (polls of the last three weeks before election day)',
                             'preTrend': 'No trend. 1998-2022, 13 cycles: mean 4.15 pp (midterms 4.17, range '
                                         '3.05-6.57); OLS slope +0.025 pp per year. The largest values are 2020 '
                                         '(6.89) and 1998 (6.57).',
                             'scale': 'linear',
                             'seasonal': False,
                             'short': 'Senate & governor polls',
                             'slug': 'elec-sengov-polling-avg',
                             'subtitle': 'Mean, over US Senate and governor general-election races, of the absolute '
                                         "difference between the Democrat-minus-Republican margin in the race's "
                                         'final polling average and in the result, one row per even-year cycle. '
                                         '1998-2022: races with at least three polls in the last 21 days in '
                                         "FiveThirtyEight's pollster-ratings database, race average = simple mean of "
                                         "those polls, computed here. 2026: 27 races from Pew Research Center's "
                                         "table of the mean of three published aggregators' final averages against "
                                         'unofficial results as of 2026-11-11 (a different estimator and source; see '
                                         "caveats). Mean signed error is in each row's note.",
                             'title': 'Senate and governor races: mean absolute error of final poll averages',
                             'trendQuality': 'regular',
                             'unit': 'percentage points',
                             'upstream': ['https://github.com/fivethirtyeight/data/tree/master/pollster-ratings',
                                          'https://www.pewresearch.org/short-reads/2026/11/12/a-first-look-at-polling-performance-in-2026/']},
 'elec-us-pres-aapor': {'aiExposure': 'none',
                        'bend': '2020 (4.5 absolute, +3.9 signed) is the largest error in the consistently computed '
                                'window and the task force calls it the worst national performance in 40 years - but '
                                'it is NOT outside the historical range: the report puts 1980 at 6.0 points, and '
                                '1996 at a similar level to 2020. 2016, by contrast, was an ordinary year nationally '
                                '(2.2 absolute, +1.3 signed); the 2016 failure was in state polls and in how '
                                'forecasts were read, not in national poll accuracy. The signed errors are the more '
                                'telling series: +1.3 (2016), +3.9 (2020) are both pro-Democratic, and the task '
                                'force found the 2020 miss was a systematic understatement of Republican support '
                                'rather than noise.',
                        'caveats': ['Only 7 rows, and 1980 comes from a sentence in the text describing a chart '
                                    'rather than from the table, so it is flagged confidence low; the years between '
                                    '1980 and 2000 appear only in Figure 3, which has no printed table, and were not '
                                    'read off by eye.',
                                    'This is the mean over individual polls, not the error of a poll average. A '
                                    'trailing average of the same polls was more accurate in 2020 (about 2.6 pp on '
                                    'the margin) because it weights late polls; the two are different statistics and '
                                    'should not be compared across these slugs.',
                                    'The population of polls grew enormously across the window - hundreds of '
                                    'national polls per cycle by 2020 against dozens in 2000 - and the mix shifted '
                                    "from live telephone toward online opt-in panels, so the 'average poll' is a "
                                    'different object in each row.',
                                    'Errors are strongly correlated within a cycle (a common house-effect-like '
                                    'miss), so six cycles is six observations, not thousands.',
                                    'Response rates to live telephone polls fell from roughly 36% in the late 1990s '
                                    'to single digits by 2020; the flat error line across 2000-2016 means weighting '
                                    'largely compensated, until it did not in 2020.',
                                    "No 2024 row: AAPOR's 2020 task force report predates it, and we could not reach "
                                    'an AAPOR publication with the same statistic for 2024 (aapor.org blocks '
                                    'automated requests). See elec-us-pres-rcp for a 2024 figure on a different '
                                    'metric.'],
                        'change2026': '',
                        'domain': 'elections',
                        'forecaster': 'evolving',
                        'forecasterNote': '',
                        'frequency': 'annual',
                        'group': 'us-presidential',
                        'lastPeriod': '',
                        'lead': 'final two weeks',
                        'preTrend': 'No improvement. Over the six consistently computed cycles 2000-2020 OLS gives '
                                    '+0.071 pp per year (+0.71 pp per decade) - the sign is upward, i.e. getting '
                                    'slightly worse, on six points, which is not a meaningful trend either way. The '
                                    'level sits between 1.8 and 2.9 pp in every cycle except 2020.',
                        'scale': 'linear',
                        'seasonal': False,
                        'short': 'US national polls (AAPOR)',
                        'slug': 'elec-us-pres-aapor',
                        'subtitle': 'Mean absolute error on the Democrat-minus-Republican margin across every public '
                                    'national presidential poll fielded in the final two weeks, as computed by the '
                                    'AAPOR task force; signed error (positive = overstated the Democrat) is in each '
                                    "row's note",
                        'title': 'AAPOR: national presidential poll error',
                        'trendQuality': 'regular',
                        'unit': 'percentage points',
                        'upstream': ['https://aapor.org/wp-content/uploads/2022/11/AAPOR-Task-Force-on-2020-Pre-Election-Polling_Report-FNL.pdf',
                                     'https://doi.org/10.1093/poq/nfy001']},
 'elec-us-pres-gallup': {'aiExposure': "none - Gallup's final estimates in this window are human-designed sample "
                                       'surveys',
                         'bend': 'One bend, and it is early: the quota-sampling failures of 1936 (12.9), 1948 (9.4) '
                                 'and 1952 (8.7) were fixed by the probability-sampling reforms that followed the '
                                 '1948 Dewey debacle, and after about 1956 the series is flat with no further '
                                 'improvement in nearly sixty years. Gallup stopped horse-race polling after 2012, '
                                 'so this series cannot speak to 2016-2024.',
                         'caveats': ["A single pollster's final estimate, not an average of the industry; it is a "
                                     "fixed metric across 20 elections precisely because it is one house's one "
                                     'number, but it is one draw, so year-to-year scatter is large.',
                                     "Gallup's definition of the 'final estimate' was not constant: in 1944 and 1948 "
                                     'the final figure is from mid-October (Gallup stopped polling early), while '
                                     'from the 1950s it is a final-days allocation of undecideds. The 1948 error is '
                                     'therefore partly a lead-time artefact as well as a sampling failure.',
                                     'Most pre-2000 Gallup figures are printed to the whole percentage point, so '
                                     'each margin carries up to about +/-1 pp of rounding; 1936, 1944, 1948 and 1956 '
                                     'are given to 0.5.',
                                     'Margin errors here are roughly twice the size of the candidate-share errors in '
                                     "the polling-error group; do not compare the two series' levels.",
                                     'Third-party shares (Thurmond 1948, Wallace 1968, Anderson 1980, Perot '
                                     '1992/1996, Nader 2000) are printed in the source but excluded from the margin, '
                                     'which is the standard two-party-margin convention; the years with large '
                                     'third-party votes are the years where that convention matters most.',
                                     'Gallup ceased presidential horse-race polling after 2012, so the series stops '
                                     'there - a change in the source, not in polling accuracy.',
                                     "Errors within an election are a single draw from one house's method; this is "
                                     'one observation per election, 20 in total.'],
                         'change2026': '',
                         'domain': 'elections',
                         'forecaster': 'evolving',
                         'forecasterNote': '',
                         'frequency': 'annual',
                         'group': 'us-presidential',
                         'lastPeriod': '',
                         'lead': 'final pre-election estimate (days, varies by year)',
                         'preTrend': 'Over the whole span OLS gives -0.062 pp per year (-0.62 pp per decade, r = '
                                     '-0.46, mean 4.53 pp) - but that entire decline is the pre-1956 era. From 1956 '
                                     'on the slope is +0.025 pp per year, i.e. slightly upward, mean 3.28 pp, r = '
                                     '+0.22. Decade means: 12.9 (1936), 6.6 (1940s), 6.2 (1950s), 2.5 (1960s), 2.0 '
                                     '(1970s), 3.7 (1980s), 4.5 (1990s), 3.1 (2000s), 4.9 (2012). Log scale does not '
                                     'straighten it.',
                         'scale': 'linear',
                         'seasonal': False,
                         'short': 'Gallup final poll',
                         'slug': 'elec-us-pres-gallup',
                         'subtitle': "Absolute error of Gallup's final pre-election estimate on the "
                                     'Democrat-minus-Republican margin in US presidential elections, 1936-2012 '
                                     '(signed error, positive = overstated the Democrat, is in the note of each row)',
                         'title': 'Gallup final poll: error on the margin',
                         'trendQuality': 'regular',
                         'unit': 'percentage points',
                         'upstream': ['https://www.presidency.ucsb.edu/statistics/data/election-year-presidential-preferences',
                                      'https://www.presidency.ucsb.edu/node/323909']},
 'elec-us-pres-rcp': {'aiExposure': 'none',
                      'bend': 'None. The point of this slug is that the 2016 and 2020 misses are not outside the '
                              "range: the largest error in the window is 2012 (2.9 pp, and in the Republicans' "
                              'favour), with 2020 (2.6 pp) next and 2016 (1.2 pp) among the best. Four of the five '
                              'misses overstated the Democrat; 2012 is the exception. 2024 (1.6 pp) was better than '
                              '2020 but worse than 2016 - a poll average, not a mean over polls, which is why these '
                              'numbers are smaller than the AAPOR series for the same years.',
                      'caveats': ["Only five elections, and the series starts in 2008 because RCP's averages are the "
                                  'earliest consistently published national poll average; a longer poll-average '
                                  'series does not exist.',
                                  "The two secondary compilations of RCP's own numbers disagree for 2020 (see that "
                                  "row's note), and realclearpolling.com refused automated fetches, so the 2020 row "
                                  'could not be verified at source and is flagged low.',
                                  'RCP figures for 2008 and 2012 are printed to the whole percentage point, so those '
                                  'margins carry up to about +/-1 pp of rounding - the same size as the errors being '
                                  'measured.',
                                  "RCP's average is an unweighted trailing average of recent polls with a "
                                  "house-selection rule that has changed over time; 'the RCP final average' is not a "
                                  'fixed estimator across 2008-2024.',
                                  'This measures an aggregate, not the polls: it is systematically smaller than the '
                                  'mean error over individual polls (the AAPOR slug) for the same cycles. Do not '
                                  'read the two as the same quantity.',
                                  'A national popular-vote average says nothing about the state-level and Electoral '
                                  'College errors that caused the 2016 and 2020 reputational damage; state polls '
                                  'were worse in both years (AAPOR: 5.1 pp absolute in each).',
                                  'No model-brier series was built. FiveThirtyEight was the only party that ever '
                                  'published a consistently computed, downloadable cross-cycle scoring series (the '
                                  'Checking Our Work calibration/Brier data covering its forecasts from 2008); ABC '
                                  'shut FiveThirtyEight down in March 2025 and '
                                  'projects.fivethirtyeight.com/checking-our-work-data/ now returns an ABC News HTML '
                                  'page for every file path, so the data are no longer retrievable. The '
                                  'github.com/fivethirtyeight/data repository retains only '
                                  'forecast-review/forecast_results_2018.csv (one cycle) plus raw forecast outputs '
                                  'for 2020 and 2022, with no scores.',
                                  'The remaining published election Brier/log scores were each computed by a '
                                  'different party with a different method, different race universe and different '
                                  'scoring window (FiveThirtyEight, The Economist, Silver Bulletin, academic '
                                  'forecasters). Splicing them would produce a score series that is not comparable '
                                  'across cycles and would answer the accuracy question falsely, so it was not '
                                  'built.',
                                  'The 538 pollster-ratings file '
                                  'github.com/fivethirtyeight/data/pollster-ratings/raw_polls.csv is still live and '
                                  'holds per-poll errors for 1998-2023, but it was never updated with 2024, so it '
                                  'cannot extend any US series past 2020.'],
                      'change2026': '',
                      'domain': 'elections',
                      'forecaster': 'evolving',
                      'forecasterNote': '',
                      'frequency': 'annual',
                      'group': 'us-presidential',
                      'lastPeriod': '',
                      'lead': 'final national average on election eve',
                      'preTrend': 'Five points, no trend: OLS gives +0.053 pp per year. Values are 0.4 (2008), 2.9 '
                                  '(2012), 1.2 (2016), 2.6 (2020), 1.6 (2024), mean 1.74 pp. With five observations '
                                  'and this scatter no rate of improvement can be claimed; linear and log scales are '
                                  'equally uninformative.',
                      'scale': 'linear',
                      'seasonal': False,
                      'short': 'RCP final average',
                      'slug': 'elec-us-pres-rcp',
                      'subtitle': 'Absolute error of the RealClearPolitics final national polling average on the '
                                  'Democrat-minus-Republican margin, US presidential elections 2008-2024; signed '
                                  "error (positive = overstated the Democrat) in each row's note",
                      'title': 'RCP final national average: error on the margin',
                      'trendQuality': 'short',
                      'unit': 'percentage points',
                      'upstream': ['https://www.presidency.ucsb.edu/statistics/data/election-year-presidential-preferences',
                                   'https://en.wikipedia.org/wiki/Opinion_polling_for_United_States_presidential_elections',
                                   'https://www.realclearpolitics.com/epolls/2020/president/us/general_election_trump_vs_biden-6247.html']},
 'epi-covid-relwis-1wk': {'aiExposure': 'medium; many of the ~30 contributing teams used machine-learning or '
                                        'statistical-learning models, but no source credits the ensemble to a '
                                        'machine-learning method.',
                          'bend': 'None visible. Eleven to twelve quarters is far too short to see one even if it '
                                  'existed.',
                          'caveats': ['This is a quantity I computed, not one anybody published. The INPUTS '
                                      '(per-forecast WIS for both models) are published; the quarterly ratio is '
                                      'mine. Cramer et al. 2022 PNAS publish only a single pooled relative WIS of '
                                      '0.61 for the ensemble over the whole 2020-2021 window, and their companion '
                                      "repo publishes three coarse 'phase' values (summer 0.68, winter 0.57, delta "
                                      '0.61) computed with a different, pairwise relative-WIS definition. Do not '
                                      'splice those into this series.',
                                      "The ratio of mean WIS is not the same statistic as scoringutils' pairwise "
                                      'relative WIS used by FluSight, so the COVID and FluSight series in this group '
                                      'are NOT on the same scale and should not be compared point for point.',
                                      'The hub only ran from 2020 to 2023, and the ensemble has paired scores from '
                                      '2020-06-13 to 2023-03-04, so the series is at most 12 quarters long. No trend '
                                      'could be detected over three years even if one existed.',
                                      "National-level only, incident deaths only. The hub's state-level and "
                                      'case/hospitalisation scores are separate populations.',
                                      'Ground truth is the Delphi/JHU revised series; COVID death counts were '
                                      'revised, and the score cards reflect the data as of the September 2023 build.',
                                      'The first and last quarters have fewer than 13 forecast weeks and are marked '
                                      'confidence low.'],
                          'change2026': '',
                          'domain': 'epidemiology',
                          'forecaster': 'evolving',
                          'forecasterNote': '',
                          'frequency': 'annual',
                          'group': 'epi-forecast',
                          'lastPeriod': '',
                          'lead': '1 week ahead',
                          'preTrend': 'No trend. At 1 week ahead the ratio bounces between 0.53 and 0.85 with no '
                                      'drift; at 4 weeks ahead between 0.36 and 0.63, again with no drift. The '
                                      'variation tracks the phase of the epidemic, not the calendar.',
                          'scale': 'linear',
                          'seasonal': False,
                          'short': 'COVID hub · 1 week',
                          'slug': 'epi-covid-relwis-1wk',
                          'subtitle': "Ratio of the COVIDhub-ensemble's mean weighted interval score to the "
                                      "COVIDhub-baseline's mean weighted interval score, by calendar quarter, for "
                                      '1-week-ahead forecasts of US NATIONAL weekly incident COVID-19 deaths. '
                                      'Computed by me from the published per-forecast WIS values in the Delphi/Reich '
                                      'Lab forecast-eval score cards; a raw WIS in units of deaths is not comparable '
                                      'across quarters, the ratio is. Lower is better; below 1 means better than the '
                                      'baseline.',
                          'title': 'COVID-19 Forecast Hub ensemble: WIS relative to baseline, 1 week ahead',
                          'trendQuality': 'short',
                          'unit': 'ensemble mean WIS / baseline mean WIS',
                          'upstream': ['https://delphi.cmu.edu/forecast-eval/',
                                       'https://github.com/cmu-delphi/forecast-eval',
                                       'https://github.com/reichlab/covid19-forecast-hub',
                                       'https://www.pnas.org/doi/10.1073/pnas.2113561119']},
 'epi-covid-relwis-4wk': {'aiExposure': 'medium; many of the ~30 contributing teams used machine-learning or '
                                        'statistical-learning models, but no source credits the ensemble to a '
                                        'machine-learning method.',
                          'bend': 'None visible. Eleven to twelve quarters is far too short to see one even if it '
                                  'existed.',
                          'caveats': ['This is a quantity I computed, not one anybody published. The INPUTS '
                                      '(per-forecast WIS for both models) are published; the quarterly ratio is '
                                      'mine. Cramer et al. 2022 PNAS publish only a single pooled relative WIS of '
                                      '0.61 for the ensemble over the whole 2020-2021 window, and their companion '
                                      "repo publishes three coarse 'phase' values (summer 0.68, winter 0.57, delta "
                                      '0.61) computed with a different, pairwise relative-WIS definition. Do not '
                                      'splice those into this series.',
                                      "The ratio of mean WIS is not the same statistic as scoringutils' pairwise "
                                      'relative WIS used by FluSight, so the COVID and FluSight series in this group '
                                      'are NOT on the same scale and should not be compared point for point.',
                                      'The hub only ran from 2020 to 2023, and the ensemble has paired scores from '
                                      '2020-06-13 to 2023-03-04, so the series is at most 12 quarters long. No trend '
                                      'could be detected over three years even if one existed.',
                                      "National-level only, incident deaths only. The hub's state-level and "
                                      'case/hospitalisation scores are separate populations.',
                                      'Ground truth is the Delphi/JHU revised series; COVID death counts were '
                                      'revised, and the score cards reflect the data as of the September 2023 build.',
                                      'The first and last quarters have fewer than 13 forecast weeks and are marked '
                                      'confidence low.'],
                          'change2026': '',
                          'domain': 'epidemiology',
                          'forecaster': 'evolving',
                          'forecasterNote': '',
                          'frequency': 'annual',
                          'group': 'epi-forecast',
                          'lastPeriod': '',
                          'lead': '4 weeks ahead',
                          'preTrend': 'No trend. At 1 week ahead the ratio bounces between 0.53 and 0.85 with no '
                                      'drift; at 4 weeks ahead between 0.36 and 0.63, again with no drift. The '
                                      'variation tracks the phase of the epidemic, not the calendar.',
                          'scale': 'linear',
                          'seasonal': False,
                          'short': 'COVID hub · 4 weeks',
                          'slug': 'epi-covid-relwis-4wk',
                          'subtitle': "Ratio of the COVIDhub-ensemble's mean weighted interval score to the "
                                      "COVIDhub-baseline's mean weighted interval score, by calendar quarter, for "
                                      '4-week-ahead forecasts of US NATIONAL weekly incident COVID-19 deaths. '
                                      'Computed by me from the published per-forecast WIS values in the Delphi/Reich '
                                      'Lab forecast-eval score cards; a raw WIS in units of deaths is not comparable '
                                      'across quarters, the ratio is. Lower is better; below 1 means better than the '
                                      'baseline.',
                          'title': 'COVID-19 Forecast Hub ensemble: WIS relative to baseline, 4 weeks ahead',
                          'trendQuality': 'short',
                          'unit': 'ensemble mean WIS / baseline mean WIS',
                          'upstream': ['https://delphi.cmu.edu/forecast-eval/',
                                       'https://github.com/cmu-delphi/forecast-eval',
                                       'https://github.com/reichlab/covid19-forecast-hub',
                                       'https://www.pnas.org/doi/10.1073/pnas.2113561119']},
 'med-cardiac-ad2016-auroc': {'aiExposure': 'none, all versions are regression-derived point scores or equations '
                                            'built by clinical epidemiologists',
                              'bend': 'The gain is between the 1999 model and the two later ones, which are tied.',
                              'caveats': ['Read from the abstract of Ad et al., Ann Thorac Surg 2016 (via Europe '
                                          'PMC; article not open access, tables not read). Single US centre, all '
                                          'cardiac surgery since 2001, observed operative mortality 1.8%.',
                                          "The abstract says 'EuroSCORE I' without stating additive or logistic; its "
                                          'mean predicted mortality of 7.8% indicates the logistic version. It is '
                                          'dated 1999 (original EuroSCORE); the STS score is dated 2008 (the STS '
                                          '2008 models).',
                                          'The three-way comparison covers only procedures the STS model '
                                          'accommodates; in the 5,880 procedures it does not cover, EuroSCORE II had '
                                          'AUC 0.754 against 0.688 for EuroSCORE I.'],
                              'change2026': '',
                              'domain': 'medicine',
                              'forecaster': 'evolving',
                              'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                                'formula applied to the same patients; the patients are fixed and '
                                                'the algorithm changes.',
                              'frequency': 'annual',
                              'group': 'cardiac-surgery',
                              'lastPeriod': '',
                              'lead': 'operative (30-day / in-hospital) death',
                              'preTrend': '0.181 (EuroSCORE I, 1999), 0.154 (STS, 2008), 0.156 (EuroSCORE II, 2012): '
                                          '14% lower from the 1999 model to the 2012 one, about 1.1% a year.',
                              'scale': 'linear',
                              'seasonal': False,
                              'short': 'Cardiac surgery · 3 scores',
                              'slug': 'med-cardiac-ad2016-auroc',
                              'subtitle': '1 - AUROC for operative mortality in 11,788 cardiac-surgery patients at '
                                          'one US centre, for the original EuroSCORE, the STS risk score and '
                                          'EuroSCORE II applied to the same patients; each plotted at the year the '
                                          'model was published.',
                              'title': 'Cardiac surgery operative mortality: EuroSCORE I, STS, EuroSCORE II on one '
                                       'cohort',
                              'trendQuality': 'regular',
                              'unit': '1 - AUROC',
                              'upstream': ['https://doi.org/10.1016/j.athoracsur.2016.01.105']},
 'med-cardiac-ad2016-calib': {'aiExposure': 'none, all versions are regression-derived point scores or equations '
                                            'built by clinical epidemiologists',
                              'bend': 'The large gain is re-estimation on contemporary data; the two later models '
                                      'differ little.',
                              'caveats': ['Read from the abstract of Ad et al., Ann Thorac Surg 2016 (via Europe '
                                          'PMC; article not open access, tables not read). Single US centre, all '
                                          'cardiac surgery since 2001, observed operative mortality 1.8%.',
                                          "The abstract says 'EuroSCORE I' without stating additive or logistic; its "
                                          'mean predicted mortality of 7.8% indicates the logistic version. It is '
                                          'dated 1999 (original EuroSCORE); the STS score is dated 2008 (the STS '
                                          '2008 models).',
                                          'The three-way comparison covers only procedures the STS model '
                                          'accommodates; in the 5,880 procedures it does not cover, EuroSCORE II had '
                                          'AUC 0.754 against 0.688 for EuroSCORE I.',
                                          'Computed here: 7.8/1.8 = 4.33, 2.7/1.8 = 1.50, 3.3/1.8 = 1.83, each from '
                                          'percentages published to one decimal, so the ratios carry rounding error '
                                          'of several percent.',
                                          "All three models over-predict in this cohort; much of EuroSCORE I's "
                                          'miscalibration is the fall in surgical mortality since it was derived, '
                                          'i.e. drift of a fixed formula (see med-euroscore-drift-calib).'],
                              'change2026': '',
                              'domain': 'medicine',
                              'forecaster': 'evolving',
                              'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                                'formula applied to the same patients; the patients are fixed and '
                                                'the algorithm changes.',
                              'frequency': 'annual',
                              'group': 'cardiac-surgery',
                              'lastPeriod': '',
                              'lead': 'operative (30-day / in-hospital) death',
                              'preTrend': 'Over-prediction falls from 4.3 times observed (EuroSCORE I, 1999) to 1.5 '
                                          'times (STS, 2008) and 1.8 times (EuroSCORE II, 2012).',
                              'scale': 'log',
                              'seasonal': False,
                              'short': 'Cardiac surgery · calibration',
                              'slug': 'med-cardiac-ad2016-calib',
                              'subtitle': '|mean predicted mortality / observed mortality - 1| in the same 11,788 '
                                          'patients as med-cardiac-ad2016-auroc; computed here from the published '
                                          'mean predicted mortality of each score and the observed 1.8%, not '
                                          'published as a ratio.',
                              'title': 'Cardiac surgery operative mortality, calibration-in-the-large: EuroSCORE I, '
                                       'STS, EuroSCORE II',
                              'trendQuality': 'regular',
                              'unit': '|predicted/observed - 1|',
                              'upstream': ['https://doi.org/10.1016/j.athoracsur.2016.01.105']},
 'med-cvd-kpsc-pce-prevent': {'aiExposure': 'none, all versions are regression-derived point scores or equations '
                                            'built by clinical epidemiologists',
                              'bend': 'None in discrimination. Calibration is where the generations differ: '
                                      'predicted/observed was 1.80-2.18 for the PCEs against 0.85-1.36 for PREVENT '
                                      'across subgroups.',
                              'caveats': ['Read from the abstract of Zhou et al., J Am Heart Assoc 2025 (doi '
                                          '10.1161/JAHA.124.039454), via Europe PMC; the full tables were not read.',
                                          'A second head-to-head, UK Biobank (n=368,125; Ambrosio et al. 2025), '
                                          'agrees: C statistic 0.729 PCE vs 0.728 PREVENT in women, 0.688 vs 0.687 '
                                          'in men.',
                                          'Calibration figures are ranges across sex and race/ethnicity groups, so '
                                          'no single calibration series is emitted.'],
                              'change2026': '',
                              'domain': 'medicine',
                              'forecaster': 'evolving',
                              'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                                'formula applied to the same patients; the patients are fixed and '
                                                'the algorithm changes.',
                              'frequency': 'annual',
                              'group': 'cvd-10y',
                              'lastPeriod': '',
                              'lead': '10 y',
                              'preTrend': '0.259 (PCE, 2013), 0.259 (PREVENT Base, 2023), 0.257 (PREVENT Full, '
                                          '2023): no change in discrimination in ten years.',
                              'scale': 'linear',
                              'seasonal': False,
                              'short': 'Heart risk, US · PCE vs PREVENT',
                              'slug': 'med-cvd-kpsc-pce-prevent',
                              'subtitle': "1 - Harrell's C for 10-year atherosclerotic cardiovascular disease in "
                                          '559,241 Kaiser Permanente Southern California adults aged 40-75 followed '
                                          '2009-2019, for the 2013 pooled cohort equations and the 2023 PREVENT '
                                          'equations on the same patients.',
                              'title': '10-year ASCVD risk, US adults: pooled cohort equations versus PREVENT',
                              'trendQuality': 'regular',
                              'unit': '1 - AUROC',
                              'upstream': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC12074788/',
                                           'https://pmc.ncbi.nlm.nih.gov/articles/PMC12159927/']},
 'med-cvd-qr4-england-women40': {'aiExposure': 'none, all versions are regression-derived point scores or equations '
                                               'built by clinical epidemiologists',
                                 'bend': "PCE and SCORE2 are tied; QR4, derived on the same country's records by the "
                                         "study's own authors, is 0.014 better.",
                                 'caveats': ['Values are quoted in the Results text of Hippisley-Cox et al., Nat Med '
                                             '2024 (they summarise Extended Data Table 4, which is an image and was '
                                             "not read directly); the men's values are not given in the text ('a "
                                             "similar pattern for men').",
                                             'The validation is by the developers of QR4 on a held-out cohort from '
                                             'the same source (QResearch) as its derivation cohort; PCE and SCORE2 '
                                             'were built elsewhere for somewhat narrower outcome definitions.',
                                             'The number of women aged 40+ in the validation cohort is not stated in '
                                             'the text, so no n is recorded (the whole English validation cohort is '
                                             '3,246,602 people aged 18-84).'],
                                 'change2026': '',
                                 'domain': 'medicine',
                                 'forecaster': 'evolving',
                                 'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                                   'formula applied to the same patients; the patients are fixed and '
                                                   'the algorithm changes.',
                                 'frequency': 'annual',
                                 'group': 'cvd-10y',
                                 'lastPeriod': '',
                                 'lead': '10 y',
                                 'preTrend': '0.233 (pooled cohort equations, 2013), 0.233 (SCORE2, 2021), 0.219 '
                                             '(QR4, 2024): 6% lower in 11 years, all of it from the last step.',
                                 'scale': 'linear',
                                 'seasonal': False,
                                 'short': 'Heart risk, England · to QR4',
                                 'slug': 'med-cvd-qr4-england-women40',
                                 'subtitle': '1 - C statistic (competing-risk concordance) for 10-year '
                                             'cardiovascular disease in women aged 40 and over in the QResearch '
                                             'English validation cohort, for three risk algorithms evaluated side by '
                                             'side; each plotted at the year it was published.',
                                 'title': '10-year cardiovascular risk, English women 40+: PCE, SCORE2, QR4 on one '
                                          'cohort',
                                 'trendQuality': 'regular',
                                 'unit': '1 - AUROC',
                                 'upstream': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC11108771/']},
 'med-cvd-thin-men': {'aiExposure': 'none, all versions are regression-derived point scores or equations built by '
                                    'clinical epidemiologists',
                      'bend': 'Nearly all of the gain is Framingham to QRISK1; QRISK1 to QRISK2 adds 0.002.',
                      'caveats': ['One external cohort (THIN, UK general practice, 1.58 million patients aged 35-74, '
                                  '71,465 events); AUROC from Table 3 of Collins & Altman, BMJ 2010;340:c2442.',
                                  "'NICE Framingham' is the Anderson 1991 Framingham equation with the adjustments "
                                  'NICE recommended, dated 1991 here; it was derived on 5,573 US participants (as '
                                  "stated in the paper's discussion), the QRISK scores on UK primary-care data, so "
                                  'part of the gain is a change of derivation population, not of method.',
                                  'Brier scores in the same table barely move (women 0.054, 0.052, 0.052; men 0.082, '
                                  '0.076, 0.076 for Framingham, QRISK1, QRISK2).',
                                  'Missing risk-factor data were multiply imputed (cholesterol ratio missing for '
                                  'about 75%).'],
                      'change2026': '',
                      'domain': 'medicine',
                      'forecaster': 'evolving',
                      'forecasterNote': 'Each row is a different, later-published version of the scoring formula '
                                        'applied to the same patients; the patients are fixed and the algorithm '
                                        'changes.',
                      'frequency': 'annual',
                      'group': 'cvd-10y',
                      'lastPeriod': '',
                      'lead': '10 y',
                      'preTrend': 'Error falls from 0.250 (Framingham, 1991) to 0.229 (QRISK1, 2007) and 0.227 '
                                  '(QRISK2, 2008): 9% lower over 17 years, 0.6% a year.',
                      'scale': 'linear',
                      'seasonal': False,
                      'short': 'Heart risk, UK men · 3 scores',
                      'slug': 'med-cvd-thin-men',
                      'subtitle': '1 - AUROC for predicting a first cardiovascular event within 10 years in UK men '
                                  'aged 35-74 (THIN primary-care cohort), for three successive risk equations '
                                  'evaluated on the same patients; each plotted at the year the equation was '
                                  'published.',
                      'title': '10-year cardiovascular risk, UK men: Framingham, QRISK1, QRISK2 on one cohort',
                      'trendQuality': 'regular',
                      'unit': '1 - AUROC',
                      'upstream': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC2869403/']},
 'med-cvd-thin-women': {'aiExposure': 'none, all versions are regression-derived point scores or equations built by '
                                      'clinical epidemiologists',
                        'bend': 'Nearly all of the gain is Framingham to QRISK1; QRISK1 to QRISK2 adds 0.002.',
                        'caveats': ['One external cohort (THIN, UK general practice, 1.58 million patients aged '
                                    '35-74, 71,465 events); AUROC from Table 3 of Collins & Altman, BMJ '
                                    '2010;340:c2442.',
                                    "'NICE Framingham' is the Anderson 1991 Framingham equation with the adjustments "
                                    'NICE recommended, dated 1991 here; it was derived on 5,573 US participants (as '
                                    "stated in the paper's discussion), the QRISK scores on UK primary-care data, so "
                                    'part of the gain is a change of derivation population, not of method.',
                                    'Brier scores in the same table barely move (women 0.054, 0.052, 0.052; men '
                                    '0.082, 0.076, 0.076 for Framingham, QRISK1, QRISK2).',
                                    'Missing risk-factor data were multiply imputed (cholesterol ratio missing for '
                                    'about 75%).'],
                        'change2026': '',
                        'domain': 'medicine',
                        'forecaster': 'evolving',
                        'forecasterNote': 'Each row is a different, later-published version of the scoring formula '
                                          'applied to the same patients; the patients are fixed and the algorithm '
                                          'changes.',
                        'frequency': 'annual',
                        'group': 'cvd-10y',
                        'lastPeriod': '',
                        'lead': '10 y',
                        'preTrend': 'Error falls from 0.226 (Framingham, 1991) to 0.201 (QRISK1, 2007) and 0.199 '
                                    '(QRISK2, 2008): 12% lower over 17 years, 0.7% a year.',
                        'scale': 'linear',
                        'seasonal': False,
                        'short': 'Heart risk, UK women · 3 scores',
                        'slug': 'med-cvd-thin-women',
                        'subtitle': '1 - AUROC for predicting a first cardiovascular event within 10 years in UK '
                                    'women aged 35-74 (THIN primary-care cohort), for three successive risk '
                                    'equations evaluated on the same patients; each plotted at the year the equation '
                                    'was published.',
                        'title': '10-year cardiovascular risk, UK women: Framingham, QRISK1, QRISK2 on one cohort',
                        'trendQuality': 'regular',
                        'unit': '1 - AUROC',
                        'upstream': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC2869403/']},
 'med-ehrshot-operational-all': {'aiExposure': 'high, the comparison is general-purpose LLM embedding models against '
                                               'a purpose-built EHR foundation model and boosted trees on identical '
                                               'patients',
                                 'bend': 'No improvement: through August 2026 no LLM-based encoder beats the 2023 '
                                         'baselines on these prognosis tasks, and the best LLM+foundation-model '
                                         'combination ties them.',
                                 'caveats': ['EHRSHOT: 6,739 adult Stanford Medicine patients with a fixed released '
                                             "train/validation/test split; the 'Operational Outcomes' group is the "
                                             'mean over three prognosis tasks (long length of stay, 30-day '
                                             "readmission, ICU transfer). The EHRSHOT paper's task table gives test "
                                             'splits of 2,195 / 2,189 / 2,037 labels (1,238 / 1,190 / 1,154 '
                                             'patients) for the three tasks; the value is a mean over tasks, so no '
                                             'single n is recorded.',
                                             "All rows come from one paper's table. The three 2023 baselines are "
                                             'reported there as taken from the EHRSHOT paper and are dated to it; '
                                             'the LLM rows are dated to the arXiv version they are read from.',
                                             'The LLM numbers moved between versions of the same preprint '
                                             '(Qwen3-Emb-8B: 0.776 in v4, 0.797 in v6; count-GBM: 0.774 in v4, 0.824 '
                                             'in v6), so version matters; v1 (Feb 2025) values were not read.',
                                             "'Full training set' setting only; EHRSHOT's main purpose is few-shot "
                                             'evaluation, where pretrained models do relatively better.',
                                             'Confidence intervals are about +/-0.02, so 0.797 versus 0.824 is a '
                                             'real but modest gap and 0.821 versus 0.824 is a tie.',
                                             'The other task groups (lab results, new diagnoses, chest X-ray '
                                             'findings) are diagnosis-like rather than prognosis and are not '
                                             'emitted; on the macro average over all four groups the LLM+CLMBR '
                                             'combination (0.788) is ahead of CLMBR (0.769) and count-GBM (0.777).'],
                                 'change2026': '',
                                 'domain': 'medicine',
                                 'forecaster': 'evolving',
                                 'forecasterNote': 'Fixed benchmark and split; the model changes from row to row.',
                                 'frequency': 'annual',
                                 'group': 'ehrshot',
                                 'lastPeriod': '',
                                 'lead': 'hospital-stay outcomes (long stay, ICU transfer) and 30-day readmission',
                                 'preTrend': 'Only two dates of evidence: the July 2023 baselines (count features + '
                                             'boosted trees and the CLMBR foundation model, both 0.176) and '
                                             'LLM-based encoders in 2025-2026 (0.203-0.237 alone; 0.179 combined '
                                             'with CLMBR).',
                                 'scale': 'linear',
                                 'seasonal': False,
                                 'short': 'EHRSHOT · incl. LLM encoders',
                                 'slug': 'med-ehrshot-operational-all',
                                 'subtitle': "1 - mean AUROC over the three EHRSHOT 'Operational Outcomes' tasks "
                                             '(long length of stay, 30-day readmission, ICU transfer), models '
                                             'trained on the full training set and scored on the fixed EHRSHOT test '
                                             'split; one row per model, dated by the publication it comes from.',
                                 'title': 'EHRSHOT operational-outcome prediction: baselines versus LLM encoders',
                                 'trendQuality': 'regular',
                                 'unit': '1 - AUROC',
                                 'upstream': ['https://arxiv.org/abs/2502.17403v6',
                                              'https://arxiv.org/abs/2307.02028',
                                              'https://som-shahlab.github.io/ehrshot-website/']},
 'med-ehrshot-rerun-2026': {'aiExposure': 'high, all are learned EHR representation models; none is a '
                                          'general-purpose LLM',
                            'bend': 'The 2026 entry (0.256) is 2.5 points below the 2023 best, but it is the '
                                    "proposing paper's own method; the other 2026 method in the table (TACT, 0.356) "
                                    'is worse than the 2020 one.',
                            'caveats': ["One paper's reruns under its own pretraining budget: every baseline scores "
                                        'far below its officially released version (CLMBR-T 0.719 here against 0.777 '
                                        'with the official weights, MOTOR 0.602), so levels are not comparable with '
                                        'the other EHRSHOT series.',
                                        'Baselines were adapted or re-implemented by the authors of the newest '
                                        'method; treat the 2026 gap as an upper bound.',
                                        'The 14-task macro average is dominated by lab-result and new-diagnosis '
                                        'tasks; only three tasks are prognosis in the strict sense.',
                                        'Test-set sizes are not given with the table; no n recorded.'],
                            'change2026': '',
                            'domain': 'medicine',
                            'forecaster': 'evolving',
                            'forecasterNote': 'Fixed benchmark and protocol within one study; the method changes '
                                              'from row to row.',
                            'frequency': 'annual',
                            'group': 'ehrshot',
                            'lastPeriod': '',
                            'lead': 'mixed: hospital outcomes, lab results within the stay, new diagnoses within a '
                                    'year',
                            'preTrend': 'Best-so-far among the reruns: 0.321 (BEHRT, 2020), 0.301 (BYOS-EHR, 2021), '
                                        '0.281 (CLMBR-T, 2023), then no better through 2025 (ETHOS 0.297, EHRMamba '
                                        '0.293); about 4% a year 2020-2023.',
                            'scale': 'linear',
                            'seasonal': False,
                            'short': 'EHRSHOT · methods rerun',
                            'slug': 'med-ehrshot-rerun-2026',
                            'subtitle': '1 - macro AUROC across the 14 binary EHRSHOT tasks with full supervision, '
                                        'every method pretrained and evaluated by one November 2026 paper under a '
                                        'common protocol; each method is plotted at the year printed beside it in '
                                        "that paper's table.",
                            'title': 'EHRSHOT: EHR representation methods of 2020-2026 rerun side by side',
                            'trendQuality': 'regular',
                            'unit': '1 - AUROC',
                            'upstream': ['https://arxiv.org/abs/2611.41419v1', 'https://arxiv.org/abs/2307.02028']},
 'med-icu-keegan2012-auroc': {'aiExposure': 'none, all versions are regression-derived point scores or equations '
                                            'built by clinical epidemiologists',
                              'bend': 'No improvement with publication date; within the APACHE lineage 1991 to 2006 '
                                      'error is 0.132 to 0.139.',
                              'caveats': ['Read from the abstract of Keegan, Gajic & Afessa, Chest 2012 (doi '
                                          '10.1378/chest.11-2164; via Europe PMC; the publisher does not allow the '
                                          'full text to be downloaded as XML, so tables were not read).',
                                          'Single tertiary referral centre (three ICUs, 2006 admissions), 283 '
                                          'deaths; all four models were poorly calibrated there (Hosmer-Lemeshow '
                                          '21.8-36.6).',
                                          'The four models are not one lineage: APACHE III to IV is a true successor '
                                          'pair; SAPS 3 and MPM0-III are newer but deliberately simpler (fewer '
                                          "variables), and the authors note 'models with more predictor variables "
                                          "performed better'."],
                              'change2026': '',
                              'domain': 'medicine',
                              'forecaster': 'evolving',
                              'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                                'formula applied to the same patients; the patients are fixed and '
                                                'the algorithm changes.',
                              'frequency': 'annual',
                              'group': 'icu-severity',
                              'lastPeriod': '',
                              'lead': 'hospital death, predicted at or within 24 h of ICU admission',
                              'preTrend': '0.132 (APACHE III, 1991), 0.199 (SAPS 3, 2005), 0.139 (APACHE IV, 2006), '
                                          '0.279 (MPM0-III, 2007): the 1991 model has the lowest error.',
                              'scale': 'linear',
                              'seasonal': False,
                              'short': 'ICU scores, one cohort (2012)',
                              'slug': 'med-icu-keegan2012-auroc',
                              'subtitle': '1 - AUROC for hospital mortality in 2,596 adult ICU patients (one US '
                                          'tertiary centre, 2006), for four severity-of-illness models applied to '
                                          'the same patients; each plotted at the year the model was published.',
                              'title': 'ICU hospital mortality: APACHE III, SAPS 3, APACHE IV, MPM0-III on one '
                                       'cohort',
                              'trendQuality': 'regular',
                              'unit': '1 - AUROC',
                              'upstream': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC3465106/']},
 'med-icu-keegan2012-brier': {'aiExposure': 'none, all versions are regression-derived point scores or equations '
                                            'built by clinical epidemiologists',
                              'bend': 'APACHE IV is 3% better than APACHE III on Brier score (it is worse on AUROC); '
                                      'the two simpler, newer models are worse on both.',
                              'caveats': ['Read from the abstract of Keegan, Gajic & Afessa, Chest 2012 (doi '
                                          '10.1378/chest.11-2164; via Europe PMC; the publisher does not allow the '
                                          'full text to be downloaded as XML, so tables were not read).',
                                          'Single tertiary referral centre (three ICUs, 2006 admissions), 283 '
                                          'deaths; all four models were poorly calibrated there (Hosmer-Lemeshow '
                                          '21.8-36.6).',
                                          'The four models are not one lineage: APACHE III to IV is a true successor '
                                          'pair; SAPS 3 and MPM0-III are newer but deliberately simpler (fewer '
                                          "variables), and the authors note 'models with more predictor variables "
                                          "performed better'."],
                              'change2026': '',
                              'domain': 'medicine',
                              'forecaster': 'evolving',
                              'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                                'formula applied to the same patients; the patients are fixed and '
                                                'the algorithm changes.',
                              'frequency': 'annual',
                              'group': 'icu-severity',
                              'lastPeriod': '',
                              'lead': 'hospital death, predicted at or within 24 h of ICU admission',
                              'preTrend': '0.0771 (APACHE III, 1991), 0.0890 (SAPS 3, 2005), 0.0749 (APACHE IV, '
                                          '2006), 0.0932 (MPM0-III, 2007).',
                              'scale': 'linear',
                              'seasonal': False,
                              'short': 'ICU scores, one cohort · Brier',
                              'slug': 'med-icu-keegan2012-brier',
                              'subtitle': 'Brier score (mean squared error of predicted probability of hospital '
                                          'death) in the same 2,596 ICU patients as med-icu-keegan2012-auroc, four '
                                          'severity models each plotted at its publication year.',
                              'title': 'ICU hospital mortality, Brier score: APACHE III, SAPS 3, APACHE IV, MPM0-III',
                              'trendQuality': 'regular',
                              'unit': 'Brier score',
                              'upstream': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC3465106/']},
 'med-icu-kuzniewicz2008-auroc': {'aiExposure': 'none, all versions are regression-derived point scores or equations '
                                                'built by clinical epidemiologists',
                                  'bend': 'The 2006 model beats the 1993 one by 15% (about 1.2% a year); the 2007 '
                                          'model, built to need far less data, is worse than both.',
                                  'caveats': ['Read from the abstract of Kuzniewicz et al., Chest 2008 (doi '
                                              '10.1378/chest.07-3061; via Europe PMC; article not open access, '
                                              'tables not read). No confidence intervals are given in the abstract.',
                                              'The three models come from three different families (SAPS, APACHE, '
                                              "MPM), so this is 'newer versus older model' rather than one lineage.",
                                              'Data abstraction took 11 min per patient for MPM0-III, 20 min for '
                                              'SAPS II and 37 min for APACHE IV: the more accurate models buy '
                                              'accuracy with more inputs.'],
                                  'change2026': '',
                                  'domain': 'medicine',
                                  'forecaster': 'evolving',
                                  'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                                    'formula applied to the same patients; the patients are fixed '
                                                    'and the algorithm changes.',
                                  'frequency': 'annual',
                                  'group': 'icu-severity',
                                  'lastPeriod': '',
                                  'lead': 'hospital death, predicted at or within 24 h of ICU admission',
                                  'preTrend': '0.127 (SAPS II, 1993), 0.108 (APACHE IV, 2006), 0.191 (MPM0-III, '
                                              '2007).',
                                  'scale': 'linear',
                                  'seasonal': False,
                                  'short': 'ICU scores, one cohort (2008)',
                                  'slug': 'med-icu-kuzniewicz2008-auroc',
                                  'subtitle': '1 - AUROC for hospital mortality in 11,300 ICU patients from 35 '
                                              'California hospitals (2001-2004), for three risk-adjustment models '
                                              'applied to the same patients; each plotted at the year the model was '
                                              'published.',
                                  'title': 'ICU hospital mortality: SAPS II, APACHE IV, MPM0-III on one cohort',
                                  'trendQuality': 'regular',
                                  'unit': '1 - AUROC',
                                  'upstream': ['https://doi.org/10.1378/chest.07-3061']},
 'med-mimic3-ihm-all': {'aiExposure': 'high, every row from 2017 is a machine-learned model; no LLM or EHR '
                                      'foundation-model result on this exact split was verified',
                        'bend': 'One step, not a trend: the move from point scores to models fitted on the '
                                "benchmark's own training data (0.223 to about 0.14), then flat for 2017-2020. "
                                'Nothing verified after 2020.',
                        'caveats': ['Benchmark: Harutyunyan et al., in-hospital mortality from the first 48 hours of '
                                    'an ICU stay in MIMIC-III (one hospital, Boston, 2001-2012), fixed released test '
                                    'split of 3,236 ICU stays.',
                                    "Rows after 2018 are each paper's own claim for its own method, read from that "
                                    "paper's table; the list of papers that kept the benchmark set-up comes from "
                                    "Bellamy, Celi & Beam (arXiv 2010.01149), which concluded 'there does not appear "
                                    'to be any significant progress in predictive performance since this benchmark '
                                    "was established'.",
                                    "The series stops in March 2020, the end of that review's coverage. Later papers "
                                    'on MIMIC-III mostly changed the cohort, the inputs (notes, MIMIC-IV) or the '
                                    'split; none was verified as like-for-like, so no 2021-2026 row is given. This '
                                    'is a gap in what was checked, not evidence of no progress.',
                                    'With 3,236 test stays the published 95% interval on one AUC is about +/-0.02, '
                                    'wider than every gap between the 2017-2020 methods.',
                                    'The four severity scores are dated by the year the score was published but were '
                                    'evaluated in 2018 on this test set by the benchmark authors; they are fixed '
                                    'formulas applied without refitting.',
                                    'Excluded: Horn et al. 2019 (M3-Mortality, GRU-D 85.7) because that paper '
                                    'discards some stays; Oh 2019, Qiu 2019, Popkes 2019, Gupta 2018 because the '
                                    'table could not be matched unambiguously to this task and split.'],
                        'change2026': '',
                        'domain': 'medicine',
                        'forecaster': 'evolving',
                        'forecasterNote': 'The data and test split are fixed and the method changes from row to row, '
                                          "so movement is the algorithm's.",
                        'frequency': 'annual',
                        'group': 'mimic3-ihm',
                        'lastPeriod': '',
                        'lead': 'in-hospital death, predicted at 48 h of ICU stay',
                        'preTrend': 'Classical severity scores 1984-2013 sit at 0.22-0.28; the first learned models '
                                    '(2017) drop to 0.14-0.16; from March 2017 to March 2020 published results stay '
                                    'between 0.127 and 0.156 with no downward slope.',
                        'scale': 'linear',
                        'seasonal': False,
                        'short': 'ICU mortality · MIMIC-III benchmark',
                        'slug': 'med-mimic3-ihm-all',
                        'subtitle': '1 - AUROC for predicting in-hospital death from the first 48 hours of an ICU '
                                    'stay, on the fixed 3,236-stay test split of the MIMIC-III benchmark '
                                    '(Harutyunyan et al.); one row per published method, dated by publication '
                                    '(severity scores by the year the score was published).',
                        'title': 'ICU in-hospital mortality on the MIMIC-III benchmark: every dated result',
                        'trendQuality': 'regular',
                        'unit': '1 - AUROC',
                        'upstream': ['https://arxiv.org/abs/1703.07771',
                                     'https://www.nature.com/articles/s41597-019-0103-9',
                                     'https://arxiv.org/abs/2010.01149',
                                     'https://github.com/YerevaNN/mimic3-benchmarks']},
 'med-physionet2012-auc-all': {'aiExposure': 'high, all entries are neural networks; none is an LLM or foundation '
                                             'model',
                               'bend': 'Flat after September 2019 on this leaderboard; the best 2019 entry is a '
                                       'rerun of the 2016 method, so most of the apparent gain is tuning and split '
                                       'choice.',
                               'caveats': ['Source is a MIRROR: paperswithcode.com was shut down in 2025; rows come '
                                           'from the pwc-archive/evaluation-tables dataset on Hugging Face (last '
                                           'public snapshot, 28 July 2025), not from the original site.',
                                           'Not one fixed test split: the PhysioNet/CinC 2012 data (ICU stays, '
                                           'in-hospital mortality from the first 48 hours) is fixed, but papers use '
                                           'different subsets (4,000-stay set A versus all 12,000) and different '
                                           'train/test splits or cross-validation, so rows are comparable only '
                                           'loosely.',
                                           "Leaderboard entries were crowd-entered and can differ from a paper's "
                                           'final version: the final version of Horn et al. reports GRU-D at 86.3 on '
                                           'P12 where the leaderboard has 86.99 from an earlier version.',
                                           "Entries listed only with AUPRC, the undated 'RNN delta-t' row, and four "
                                           "AUROC rows that restate other papers' numbers inside a 2021 paper are "
                                           'excluded.',
                                           'The leaderboard has no entry after July 2021; it stopped being updated '
                                           'long before the site closed. The official 2012 Challenge scored '
                                           'min(sensitivity, PPV) and a calibration statistic, not AUROC, so the '
                                           "Challenge's own results are not in this series."],
                               'change2026': '',
                               'domain': 'medicine',
                               'forecaster': 'evolving',
                               'forecasterNote': 'Same dataset, different published methods over time; splits are '
                                                 'not identical across papers, which weakens the comparison.',
                               'frequency': 'annual',
                               'group': 'physionet2012',
                               'lastPeriod': '',
                               'lead': 'in-hospital death, predicted at 48 h of ICU stay',
                               'preTrend': 'Fourteen results from June 2016 to July 2021 lie between 0.130 and '
                                           '0.201; the best moves from 0.158 (2016) to 0.130 (2019), about 6% a year '
                                           'over those three years, and nothing listed in 2021 beats 2019.',
                               'scale': 'linear',
                               'seasonal': False,
                               'short': 'ICU mortality · PhysioNet 2012',
                               'slug': 'med-physionet2012-auc-all',
                               'subtitle': '1 - AUROC for in-hospital mortality from the first 48 hours of ICU data, '
                                           'PhysioNet/CinC Challenge 2012 dataset, one row per leaderboard entry '
                                           'dated by its paper; read from an archived mirror of the Papers with Code '
                                           'leaderboard.',
                               'title': 'PhysioNet 2012 ICU mortality: every dated leaderboard result (mirror)',
                               'trendQuality': 'regular',
                               'unit': '1 - AUROC',
                               'upstream': ['https://huggingface.co/datasets/pwc-archive/evaluation-tables',
                                            'https://physionet.org/content/challenge-2012/1.0.0/']},
 'med-physionet2012-rerun-2026': {'aiExposure': 'high, all methods are neural networks; the 2026 entry is a '
                                                'graph-attention model, not an LLM',
                                  'bend': 'The 2026 entry (0.1360) is 1.5 points below the 2023 best, but it is the '
                                          "proposing paper's own method scored against baselines it reran itself.",
                                  'caveats': ["One paper's reruns: baselines were tuned by the authors of the newest "
                                              'method, the usual source of optimistic gaps.',
                                              'Publication years of the baseline methods are assigned here from the '
                                              "methods' original papers; they are not in the table. Three RNN "
                                              'variants and MTSFormer are omitted because no publication year could '
                                              'be assigned with confidence.',
                                              'The paper reports mean +/- std over five random seeds; the test-split '
                                              'size is not stated in the table, so no n is recorded.',
                                              'Same table also reports PhysioNet 2019 sepsis (best 90.96 vs 90.01 '
                                              'AUROC) and a MIMIC-III mortality task (90.09 vs 89.17); not emitted.'],
                                  'change2026': '',
                                  'domain': 'medicine',
                                  'forecaster': 'evolving',
                                  'forecasterNote': 'Fixed dataset and splits within one study; the method changes '
                                                    'from row to row.',
                                  'frequency': 'annual',
                                  'group': 'physionet2012',
                                  'lastPeriod': '',
                                  'lead': 'in-hospital death, predicted at 48 h of ICU stay',
                                  'preTrend': 'Best-so-far goes 0.1555 (GRU-D, 2016) to 0.1512 (Warpformer, 2023): '
                                              '0.4 percentage points in seven years, well inside the seed-to-seed '
                                              'spread of about 1-2 points.',
                                  'scale': 'linear',
                                  'seasonal': False,
                                  'short': 'PhysioNet 2012 · methods rerun',
                                  'slug': 'med-physionet2012-rerun-2026',
                                  'subtitle': '1 - AUROC for in-hospital mortality on the PhysioNet/CinC 2012 '
                                              'dataset (12,000 ICU stays, first 48 hours), all methods trained and '
                                              'tested by one 2026 paper on the same splits (mean of five seeds); '
                                              'each method is plotted at the year it was first published.',
                                  'title': 'PhysioNet 2012 ICU mortality: methods of 2016-2026 rerun side by side',
                                  'trendQuality': 'regular',
                                  'unit': '1 - AUROC',
                                  'upstream': ['https://arxiv.org/abs/2608.10969v1',
                                               'https://physionet.org/content/challenge-2012/1.0.0/']},
 'med-sepsis-raith-icu': {'aiExposure': 'none, all versions are regression-derived point scores or equations built '
                                        'by clinical epidemiologists',
                          'bend': 'The 2016 criterion is far worse than the 1996 score in ICU patients; newer is not '
                                  'better here.',
                          'caveats': ['Read from the abstract of Raith et al., JAMA 2017 (via Europe PMC; article '
                                      'not open access, tables not read). Crude (unadjusted) AUROCs with 99% '
                                      'confidence intervals of about +/-0.004.',
                                      'External validation: none of the three criteria was derived on these data.',
                                      'qSOFA was designed for use outside the ICU, where Seymour et al. found it did '
                                      'better (see med-sepsis-seymour-nonicu).'],
                          'change2026': '',
                          'domain': 'medicine',
                          'forecaster': 'evolving',
                          'forecasterNote': 'Each row is a different, later-published version of the scoring formula '
                                            'applied to the same patients; the patients are fixed and the algorithm '
                                            'changes.',
                          'frequency': 'annual',
                          'group': 'sepsis-mortality',
                          'lastPeriod': '',
                          'lead': 'in-hospital death, from the first 24 h in ICU',
                          'preTrend': '0.411 (SIRS, 1992), 0.247 (SOFA, 1996), 0.393 (qSOFA, 2016).',
                          'scale': 'linear',
                          'seasonal': False,
                          'short': 'Sepsis criteria · ANZ ICUs',
                          'slug': 'med-sepsis-raith-icu',
                          'subtitle': '1 - crude AUROC for in-hospital mortality among 184,875 adults admitted to '
                                      '182 Australian and New Zealand ICUs with an infection-related diagnosis '
                                      '(2000-2015), for SIRS, SOFA and qSOFA on the same patients; each plotted at '
                                      'the year it was published.',
                          'title': 'Sepsis criteria and in-hospital death, ANZ ICUs: SIRS, SOFA, qSOFA',
                          'trendQuality': 'regular',
                          'unit': '1 - AUROC',
                          'upstream': ['https://doi.org/10.1001/jama.2016.20328']},
 'med-sepsis-seymour-icu': {'aiExposure': 'none, all versions are regression-derived point scores or equations built '
                                          'by clinical epidemiologists',
                            'bend': 'The 2016 criterion is worse than both 1996 scores and close to the 1992 one.',
                            'caveats': ['Seymour et al., JAMA 2016 (Sepsis-3 criteria paper, doi '
                                        '10.1001/jama.2016.0288), validation half (74,454 encounters) of the UPMC '
                                        'primary cohort; values from the Results text (also in the abstract).',
                                        'AUROCs are for a baseline-risk model plus the score; the baseline model '
                                        'alone gives 0.58 in ICU and 0.69 outside ICU, so levels are not raw-score '
                                        'AUROCs.',
                                        'qSOFA (2016) was derived in the other half of this same UPMC cohort, so its '
                                        'row is a split-sample validation, not an external one; SIRS, SOFA and LODS '
                                        'were developed elsewhere.',
                                        'These are bedside criteria of very different complexity (qSOFA: three '
                                        'items, no laboratory tests), not successive refits of one model.'],
                            'change2026': '',
                            'domain': 'medicine',
                            'forecaster': 'evolving',
                            'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                              'formula applied to the same patients; the patients are fixed and the '
                                              'algorithm changes.',
                            'frequency': 'annual',
                            'group': 'sepsis-mortality',
                            'lastPeriod': '',
                            'lead': 'in-hospital death, from the time infection is suspected',
                            'preTrend': '0.36 (SIRS, 1992), 0.26 (SOFA, 1996), 0.25 (LODS, 1996), 0.34 (qSOFA, '
                                        '2016).',
                            'scale': 'linear',
                            'seasonal': False,
                            'short': 'Sepsis criteria · in the ICU',
                            'slug': 'med-sepsis-seymour-icu',
                            'subtitle': '1 - AUROC for in-hospital mortality among 7,932 encounters with suspected '
                                        'infection in the ICU (UPMC validation cohort), for four sepsis criteria '
                                        'added to a baseline risk model; each plotted at the year it was published.',
                            'title': 'Sepsis criteria and in-hospital death, patients in the ICU: SIRS, SOFA, LODS, '
                                     'qSOFA',
                            'trendQuality': 'regular',
                            'unit': '1 - AUROC',
                            'upstream': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC5433435/']},
 'med-sepsis-seymour-nonicu': {'aiExposure': 'none, all versions are regression-derived point scores or equations '
                                             'built by clinical epidemiologists',
                               'bend': 'The 2016 criterion beats SIRS and SOFA by 0.05 and 0.02 and is 0.01 short of '
                                       'the 1996 LODS.',
                               'caveats': ['Seymour et al., JAMA 2016 (Sepsis-3 criteria paper, doi '
                                           '10.1001/jama.2016.0288), validation half (74,454 encounters) of the UPMC '
                                           'primary cohort; values from the Results text (also in the abstract).',
                                           'AUROCs are for a baseline-risk model plus the score; the baseline model '
                                           'alone gives 0.58 in ICU and 0.69 outside ICU, so levels are not '
                                           'raw-score AUROCs.',
                                           'qSOFA (2016) was derived in the other half of this same UPMC cohort, so '
                                           'its row is a split-sample validation, not an external one; SIRS, SOFA '
                                           'and LODS were developed elsewhere.',
                                           'These are bedside criteria of very different complexity (qSOFA: three '
                                           'items, no laboratory tests), not successive refits of one model.'],
                               'change2026': '',
                               'domain': 'medicine',
                               'forecaster': 'evolving',
                               'forecasterNote': 'Each row is a different, later-published version of the scoring '
                                                 'formula applied to the same patients; the patients are fixed and '
                                                 'the algorithm changes.',
                               'frequency': 'annual',
                               'group': 'sepsis-mortality',
                               'lastPeriod': '',
                               'lead': 'in-hospital death, from the time infection is suspected',
                               'preTrend': '0.24 (SIRS, 1992), 0.21 (SOFA, 1996), 0.18 (LODS, 1996), 0.19 (qSOFA, '
                                           '2016).',
                               'scale': 'linear',
                               'seasonal': False,
                               'short': 'Sepsis criteria · outside the ICU',
                               'slug': 'med-sepsis-seymour-nonicu',
                               'subtitle': '1 - AUROC for in-hospital mortality among 66,522 encounters with '
                                           'suspected infection outside the ICU (UPMC validation cohort), for four '
                                           'sepsis criteria added to a baseline risk model; each plotted at the year '
                                           'it was published.',
                               'title': 'Sepsis criteria and in-hospital death, patients outside the ICU: SIRS, '
                                        'SOFA, LODS, qSOFA',
                               'trendQuality': 'regular',
                               'unit': '1 - AUROC',
                               'upstream': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC5433435/']},
 'sport-football-closing-brier': {'aiExposure': 'low-to-medium; the closing line aggregates bettors and syndicates, '
                                                'many of whom use machine-learning models, but no source credits any '
                                                'particular method and the Brier score does not move when they '
                                                'arrive.',
                                  'bend': 'None visible; the series is flat within noise for its whole '
                                          'thirteen-season span.',
                                  'caveats': ["Same confound as the pre-match series: a season's Brier score depends "
                                              "on how predictable that season's matches were, not only on forecast "
                                              "skill. The Brier skill score against each season's own home/draw/away "
                                              'base rates is likewise flat (+0.006 per decade, SE 0.010).',
                                              'Pinnacle closing odds (PSCH/PSCD/PSCA) first appear in the 2012-13 '
                                              'files, so the series cannot start earlier. 2025-26 is omitted because '
                                              'Pinnacle columns are missing or sparse for part of the big five that '
                                              'season.',
                                              'The closing line is, as expected, slightly better than the pre-match '
                                              'line in every overlapping season (e.g. 2012-13: 0.5764 closing vs '
                                              '0.5793 Bet365 pre-match), which is a sanity check that the two series '
                                              'are measuring what they claim.',
                                              'Match population varies 1725-1826 per season for the same league-size '
                                              'reasons as the pre-match series.'],
                                  'change2026': '',
                                  'domain': 'sport',
                                  'forecaster': 'evolving',
                                  'forecasterNote': '',
                                  'frequency': 'annual',
                                  'group': 'sport-forecast',
                                  'lastPeriod': '',
                                  'lead': 'at kick-off (closing line)',
                                  'preTrend': 'No improvement at all: OLS slope +0.004 Brier per decade (SE 0.008), '
                                              't=+0.5, over 2012-13 to 2024-25. The best season (2016-17, 0.549) and '
                                              'the worst (2015-16, 0.585) differ by more than any trend.',
                                  'scale': 'linear',
                                  'seasonal': False,
                                  'short': 'Football closing odds',
                                  'slug': 'sport-football-closing-brier',
                                  'subtitle': 'Three-outcome Brier score, sum_k (p_k - o_k)^2 averaged over matches '
                                              "(range 0-2), of Pinnacle's CLOSING 1X2 decimal odds with the "
                                              'overround removed proportionally, over every match in the five big '
                                              'European leagues (England, Germany, Italy, Spain, France) in the '
                                              'season. The closing line is the strongest publicly available forecast '
                                              'of a football match. Computed by me from the raw football-data.co.uk '
                                              'match files; lower is better.',
                                  'title': 'Football closing odds: Brier score of the closing 1X2 line',
                                  'trendQuality': 'regular',
                                  'unit': 'Brier score (three-outcome, 0-2)',
                                  'upstream': ['https://www.football-data.co.uk/data.php',
                                               'https://www.football-data.co.uk/notes.txt']},
 'sport-football-odds-brier': {'aiExposure': 'low; odds are set by bookmakers using in-house statistical models and '
                                             'market feedback, and no source credits a machine-learning system for '
                                             'any particular season.',
                               'bend': 'The small improvement stops around 2012-13; there is no detectable trend in '
                                       'the last fourteen seasons. Season-to-season scatter (SD about 0.013) is '
                                       'larger than the whole 24-season drift.',
                               'caveats': ['A Brier score of a betting line measures forecast skill AND how '
                                           'predictable the season happened to be. The naive within-season '
                                           "climatological Brier (using that season's own home/draw/away base rates) "
                                           'ROSE over the same period, from about 0.635 in 2002-03 to about 0.648 in '
                                           '2025-26, mainly because home advantage fell (home-win share 0.479 -> '
                                           '0.440). The Brier skill score of the odds against that benchmark '
                                           'therefore rose from about 0.05-0.07 in 2002-2004 to 0.10-0.13 in '
                                           '2016-2024 (+0.026 per decade, SE 0.004), i.e. relative skill improved '
                                           'markedly while raw error barely moved. Which of the two you call '
                                           "'forecast accuracy' changes the answer.",
                                           'Bet365 is one bookmaker, chosen because it is the only one present in '
                                           'every season from 2002-03 to 2025-26; the William Hill column (2000-01 '
                                           'to 2024-25) gives a nearly identical series.',
                                           'These are pre-match, not closing, odds; football-data.co.uk collects '
                                           'them on the Friday or the day before the match. See '
                                           'sport-football-closing-brier for the closing line.',
                                           'The match population is not perfectly constant: Serie A had 18 teams '
                                           '(306 matches) until 2003-04, Ligue 1 moved from 20 to 18 teams in '
                                           '2023-24, and 2019-20 is short because Ligue 1 was abandoned at the Covid '
                                           'break. Matches per season range from 1723 to 1826.',
                                           '2000-01 and 2001-02 are omitted because Bet365 odds are not in the '
                                           'files.'],
                               'change2026': '',
                               'domain': 'sport',
                               'forecaster': 'evolving',
                               'forecasterNote': '',
                               'frequency': 'annual',
                               'group': 'sport-forecast',
                               'lastPeriod': '',
                               'lead': 'pre-match (odds posted hours to days before kick-off)',
                               'preTrend': 'Essentially flat: OLS slope -0.011 Brier per decade (SE 0.003), i.e. '
                                           'about -2.0% per decade over 2002-03 to 2025-26, and almost all of that '
                                           'fall happens before 2012-13 (2002-2011 slope -0.015/decade, SE 0.008; '
                                           '2012-2025 slope +0.005/decade, SE 0.007).',
                               'scale': 'linear',
                               'seasonal': False,
                               'short': 'Football pre-match odds',
                               'slug': 'sport-football-odds-brier',
                               'subtitle': 'Three-outcome Brier score, sum_k (p_k - o_k)^2 averaged over matches '
                                           "(range 0-2), of Bet365's pre-match 1X2 decimal odds with the overround "
                                           'removed proportionally, over every match in the five big European '
                                           'leagues (England, Germany, Italy, Spain, France) in the season. Computed '
                                           'by me from the raw football-data.co.uk match files; lower is better.',
                               'title': 'Football betting odds: Brier score of pre-match win/draw/loss probabilities',
                               'trendQuality': 'regular',
                               'unit': 'Brier score (three-outcome, 0-2)',
                               'upstream': ['https://www.football-data.co.uk/data.php',
                                            'https://www.football-data.co.uk/notes.txt']},
 'sport-nba-brier': {'aiExposure': 'none; Elo is a fixed arithmetic rating system and FiveThirtyEight never credited '
                                   'a machine-learning model for it.',
                     'bend': 'A shallow dip through the 1980s-1990s (down to about 0.365 in 1988-1990, the era of a '
                             'few dominant teams) and a clear rise after 2019 to 0.45-0.47, the highest sustained '
                             'level in the series.',
                     'caveats': ['ONLY THE 2015-16 TO 2022-23 ROWS ARE FORECASTS. The Elo back-history was generated '
                                 "in 2015 for 'The Complete History of the NBA'; earlier rows are retrodictions and "
                                 'are marked confidence low. On the eight prospective seasons the slope is +0.070 '
                                 'per decade (SE 0.015), i.e. the published forecasts got clearly WORSE, because the '
                                 'league got more balanced.',
                                 'One fixed model applied to every season means this series measures season '
                                 'predictability, not forecasting progress.',
                                 'elo_prob1 is used rather than the later carm-elo or raptor probabilities, which '
                                 'exist only for recent seasons.',
                                 'The source file is no longer served (FiveThirtyEight closed in March 2025); values '
                                 'come from a Wayback Machine copy captured in 2023, ending with the 2022-23 season.',
                                 'Ties are impossible in the NBA, so no tie handling is needed; playoff games are '
                                 'included.'],
                     'change2026': '',
                     'domain': 'sport',
                     'forecaster': 'fixed',
                     'forecasterNote': "FiveThirtyEight's Elo is one fixed formula with fixed constants, replayed "
                                       'over every season from the box scores. Nothing about the forecaster changes '
                                       'from one year to the next, so the series cannot show forecasting getting '
                                       'better or worse; what moves it is how predictable the league was (parity, '
                                       'schedule, rule changes). It is kept as a control and is off by default on '
                                       "the page, because the page's question is whether forecasting algorithms "
                                       'improve.',
                     'frequency': 'annual',
                     'group': 'sport-forecast',
                     'lastPeriod': '',
                     'lead': 'pre-game',
                     'preTrend': 'Flat over the whole span: OLS slope +0.0006 Brier per decade (SE 0.0013) over '
                                 '1946-47 to 2022-23, i.e. +0.2% per decade, indistinguishable from zero. Since 1970 '
                                 'the slope is +0.005 per decade (SE 0.002), a slow WORSENING.',
                     'scale': 'linear',
                     'seasonal': False,
                     'short': 'NBA Elo',
                     'slug': 'sport-nba-brier',
                     'subtitle': 'Two-outcome Brier score, 2*(p - outcome)^2 averaged over all regular-season and '
                                 'playoff games in the season (same 0-2 scale as the football series), of the home '
                                 "team's pre-game Elo win probability (elo_prob1). Computed by me from "
                                 "FiveThirtyEight's nba_elo.csv; lower is better.",
                     'title': "NBA: Brier score of FiveThirtyEight's Elo pre-game win probability",
                     'trendQuality': 'regular',
                     'unit': 'Brier score (two-outcome, scaled to 0-2)',
                     'upstream': ['https://github.com/fivethirtyeight/data/tree/master/nba-elo',
                                  'https://projects.fivethirtyeight.com/nba-model/nba_elo.csv']},
 'sport-nfl-brier': {'aiExposure': 'none; Elo is a fixed arithmetic rating system and FiveThirtyEight never credited '
                                   'a machine-learning model for it.',
                     'bend': 'Error climbs steeply from about 0.33 in the 1920s-1940s to about 0.44 by 1980 and is '
                             'then flat at 0.41-0.47 for forty years. The rise reflects the NFL becoming more '
                             'competitively balanced (draft, salary cap, free agency), not the model getting worse.',
                     'caveats': ['ONLY THE 2014-2022 ROWS ARE FORECASTS. FiveThirtyEight launched its NFL Elo '
                                 'ratings in September 2014; every earlier season is a retrodiction produced in 2014 '
                                 'by running the modern model backwards over historical results. The 1920-2013 rows '
                                 "are marked confidence low for that reason and should not be read as 'forecasts in "
                                 "1950 were this good'.",
                                 'Because one fixed model is applied to every season, this series measures how '
                                 'PREDICTABLE each NFL season was, not whether forecasting improved. On the nine '
                                 'genuinely prospective seasons (2014-2022) the slope is +0.034 per decade (SE '
                                 '0.017): no improvement, if anything the opposite.',
                                 'elo_prob1 is used rather than qbelo_prob1 because the quarterback-adjusted '
                                 'probability only exists from 2008 and would break comparability; qbelo itself was '
                                 'introduced in 2015 and backfilled.',
                                 'The source file is no longer served: projects.fivethirtyeight.com now redirects to '
                                 'abcnews.com after FiveThirtyEight was shut down in March 2025. The values here '
                                 'come from a Wayback Machine copy captured in 2024, which ends with the 2022 '
                                 'season.',
                                 'Games per season grow from 42 (1943) to 285 (2021), so early rows are noisy; '
                                 'playoff games are included throughout.'],
                     'change2026': '',
                     'domain': 'sport',
                     'forecaster': 'fixed',
                     'forecasterNote': "FiveThirtyEight's Elo is one fixed formula with fixed constants, replayed "
                                       'over every season from the box scores. Nothing about the forecaster changes '
                                       'from one year to the next, so the series cannot show forecasting getting '
                                       'better or worse; what moves it is how predictable the league was (parity, '
                                       'schedule, rule changes). It is kept as a control and is off by default on '
                                       "the page, because the page's question is whether forecasting algorithms "
                                       'improve.',
                     'frequency': 'annual',
                     'group': 'sport-forecast',
                     'lastPeriod': '',
                     'lead': 'pre-game',
                     'preTrend': 'Error RISES, it does not fall: OLS slope +0.013 Brier per decade (SE 0.0014) over '
                                 '1920-2022, about +3.2% per decade; restricted to 1970-2022 it is still +0.0065 per '
                                 'decade (SE 0.0024), about +1.5% per decade.',
                     'scale': 'linear',
                     'seasonal': False,
                     'short': 'NFL Elo',
                     'slug': 'sport-nfl-brier',
                     'subtitle': 'Two-outcome Brier score, 2*(p - outcome)^2 averaged over all regular-season and '
                                 'playoff games in the season (same 0-2 scale as the three-outcome football series), '
                                 "of the home team's pre-game Elo win probability (elo_prob1). Ties count as outcome "
                                 "0.5. Computed by me from FiveThirtyEight's nfl_elo.csv; lower is better.",
                     'title': "NFL: Brier score of FiveThirtyEight's Elo pre-game win probability",
                     'trendQuality': 'regular',
                     'unit': 'Brier score (two-outcome, scaled to 0-2)',
                     'upstream': ['https://github.com/fivethirtyeight/data/tree/master/nfl-elo',
                                  'https://projects.fivethirtyeight.com/nfl-api/nfl_elo.csv']},
 'sport-spi-brier': {'aiExposure': 'low; SPI is a published statistical rating model and FiveThirtyEight never '
                                   'credited machine learning for it.',
                     'bend': 'Rises over the first three seasons then flat; with seven points no bend can be '
                             'established.',
                     'caveats': ['Every row is a genuine prospective forecast: SPI probabilities were posted before '
                                 "kick-off. This is the cleanest 'published sports forecaster' series available, and "
                                 'it shows no improvement.',
                                 'Only seven seasons. FiveThirtyEight retired the SPI club predictions, and the '
                                 'archived file stops on 2023-12-03, so the 2023-24 season is incomplete and is '
                                 'excluded.',
                                 'FiveThirtyEight revised the SPI model during the period (notably the move to '
                                 'non-shot expected goals), so this is not one frozen model.',
                                 'SPI is worse than the bookmakers over the same seasons (2016-17: 0.557 SPI vs '
                                 '0.551 Bet365; 2021-22: 0.586 vs 0.581), as expected.',
                                 'The source file is no longer served; values come from a Wayback Machine copy.'],
                     'change2026': '',
                     'domain': 'sport',
                     'forecaster': 'evolving',
                     'forecasterNote': '',
                     'frequency': 'annual',
                     'group': 'sport-forecast',
                     'lastPeriod': '',
                     'lead': 'pre-match',
                     'preTrend': 'No improvement: OLS slope +0.042 Brier per decade (SE 0.013) over 2016-17 to '
                                 '2022-23, i.e. error rose about 7% per decade, driven mostly by 2016-17 being an '
                                 'unusually predictable season (0.557) and everything after settling at 0.578-0.589.',
                     'scale': 'linear',
                     'seasonal': False,
                     'short': 'FiveThirtyEight SPI',
                     'slug': 'sport-spi-brier',
                     'subtitle': 'Three-outcome Brier score, sum_k (p_k - o_k)^2 averaged over matches (range 0-2), '
                                 "of FiveThirtyEight's published pre-match SPI win/draw/loss probabilities, over "
                                 'every match in the five big European leagues (England, Germany, Italy, Spain, '
                                 'France) in the season. Computed by me from the raw spi_matches.csv; lower is '
                                 'better.',
                     'title': 'FiveThirtyEight SPI football forecasts: Brier score',
                     'trendQuality': 'regular',
                     'unit': 'Brier score (three-outcome, 0-2)',
                     'upstream': ['https://github.com/fivethirtyeight/data/tree/master/soccer-spi',
                                  'https://projects.fivethirtyeight.com/soccer-api/club/spi_matches.csv']}}


if __name__ == "__main__":
    _compare()
