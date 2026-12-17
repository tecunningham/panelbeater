"""One cumulative step-function series per ledger, all built the same way.

Every series is a single step function of progress to date: a rising cumulative
count of events (``counts``, ``events``), a declining count of what remains when
the series has a known denominator (``remaining``), or the native value of a
standing record (``staircase``). The four shapes here are the whole vocabulary.

Each sources/<slug>/series.py calls one of the shape functions below; the call
records the series in ``RESULTS`` and build.py reads it from there. The shape
functions keep ``out_path``, ``built_by`` and ``note`` arguments that only a
drawing would use, so a counting step reads the same whether or not it draws.
"""

from __future__ import annotations

import re
from pathlib import Path

from lib.dates import NOW, period_bounds, year_fraction
from lib.table import read_csv

# label, xs (year fractions), ys: one step line.
Series = tuple[str, list[float], list[float]]

# Filled by the shape functions; build.py clears it before each series.
RESULTS: list[dict] = []


def _record(out_path=None, *, kind: str, better: str, title: str, subtitle: str, ylabel: str,
            series: list[Series], source_label: str, source_url: str,
            ylog: bool = False, tentative: list[Series] | None = None,
            **_drawing_only) -> None:
    """Record one series.

    ``kind`` says how to read the line: ``counts`` and ``events`` rise from
    zero, ``remaining`` declines toward zero, ``staircase`` is a standing
    record's own value. ``better`` is the direction of progress, ``up`` or
    ``down``. x is a year fraction, rounded to four places (about nine hours)
    so the output does not carry float noise; y is left exact. The line is
    recorded as given, without a flat extension to the snapshot date.

    ``tentative`` is the same line redrawn with the entries the series leaves
    out as unconfirmed (a pending prize submission, say).
    """
    data = {
        "kind": kind,
        "better": better,
        "title": title,
        "subtitle": subtitle,
        "ylabel": ylabel,
        "ylog": ylog,
        "now": round(NOW, 4),
        "source_label": source_label,
        "source_url": source_url,
        "series": [
            {"label": label, "x": [round(x, 4) for x in xs], "y": list(ys)}
            for label, xs, ys in series
        ],
    }
    if tentative:
        data["tentative"] = [
            {"label": label, "x": [round(x, 4) for x in xs], "y": list(ys)}
            for label, xs, ys in tentative
        ]
    RESULTS.append(data)


def counts_chart(
    out_path: Path,
    *,
    title: str,
    ylabel: str,
    period_labels: list[str],
    counts: list[float],
    source_label: str,
    source_url: str,
    built_by: str,
    subtitle: str = "Cumulative count of events to date",
    note: str = "",
) -> None:
    """Cumulative events to date, rising from zero at the first period's start.

    Each step lands at its period's end, capped at the snapshot date for the
    final partial period: the total through 2026 is only known through the day
    the data stops.
    """
    running = 0.0
    xs = [period_bounds(period_labels[0])[0]]
    ys = [0.0]
    for label, count in zip(period_labels, counts):
        running += count
        xs.append(min(period_bounds(label)[1], NOW))
        ys.append(running)
    _record(
        out_path,
        kind="counts",
        better="up",
        title=title,
        subtitle=subtitle,
        ylabel=ylabel,
        series=[("", xs, ys)],
        ylim=(0, running * 1.15),
        source_label=source_label,
        source_url=source_url,
        built_by=built_by,
        caption=f"{title}. Cumulative count over time.",
        note=note,
    )


def events_chart(
    out_path: Path,
    *,
    title: str,
    ylabel: str,
    dates: list[str],
    source_label: str,
    source_url: str,
    built_by: str,
    weights: list[float] | None = None,
    subtitle: str = "Cumulative count of events to date",
    note: str = "",
) -> None:
    """Cumulative dated events, stepping up at each event's own date.

    The counts_chart sibling is for periodic totals, which are only known at
    each period's end; an event dated to a day or a year steps the line on that
    date. Dates may be years, months or full ISO dates, and must be passed in
    ascending order so the line the reader sees is the order the CSV states.
    """
    weights = weights if weights is not None else [1.0] * len(dates)
    xs = [year_fraction(dates[0])]
    ys = [0.0]
    running = 0.0
    for date_label, weight in zip(dates, weights):
        running += weight
        xs.append(year_fraction(date_label))
        ys.append(running)
    _record(
        out_path,
        kind="events",
        better="up",
        title=title,
        subtitle=subtitle,
        ylabel=ylabel,
        series=[("", xs, ys)],
        ylim=(0, running * 1.15),
        source_label=source_label,
        source_url=source_url,
        built_by=built_by,
        caption=f"{title}. Cumulative count over time.",
        note=note,
    )


def remaining_chart(
    out_path: Path,
    *,
    title: str,
    subtitle: str,
    ylabel: str,
    xs: list[float],
    ys: list[float],
    source_label: str,
    source_url: str,
    built_by: str,
    note: str = "",
    decorate=None,
    tentative: list[Series] | None = None,
) -> None:
    """What remains of a known denominator, declining toward zero.

    The y-axis is pinned to zero so the distance still to travel is part of the
    picture: a list that has barely moved shows as a high flat line, not as a
    zoomed-in wiggle.
    """
    _record(
        out_path,
        kind="remaining",
        better="down",
        title=title,
        subtitle=subtitle,
        ylabel=ylabel,
        series=[("", xs, ys)],
        ylim=(0, max(ys) * 1.15),
        source_label=source_label,
        source_url=source_url,
        built_by=built_by,
        caption=f"{title}. Count remaining over time, toward zero.",
        note=note,
        tentative=tentative,
    )


def staircase_chart(
    out_path: Path,
    *,
    title: str,
    subtitle: str,
    ylabel: str,
    series: list[Series],
    source_label: str,
    source_url: str,
    built_by: str,
    ylog: bool = False,
    note: str = "",
    tentative: list[Series] | None = None,
) -> None:
    """A standing record's native value as a step function.

    Used where a series tracks a quantity rather than a count — an Elo, a byte
    total, an exponent — and cumulating events would discard the size of each
    step. The direction of better differs by series, so the subtitle or note
    must say which way is progress. The data file beside the PNG carries the
    same direction, read from that sentence, so the two cannot disagree.

    ``tentative`` is the same line with the entries the panel excludes as
    unconfirmed; it goes to the data file for the comparison page and is
    not drawn.
    """
    better = "down" if re.search(r"\blower\b[^;.]*\bbetter\b",
                                 f"{subtitle} {note}", re.I) else "up"
    _record(
        out_path,
        kind="staircase",
        better=better,
        title=title,
        subtitle=subtitle,
        ylabel=ylabel,
        series=series,
        ylog=ylog,
        source_label=source_label,
        source_url=source_url,
        built_by=built_by,
        caption=f"{title}. Standing value over time as a step function.",
        note=note,
        tentative=tentative,
    )


def ledger_remaining_chart(
    csv_path: Path,
    out_path: Path,
    built_by: str,
    ai_problem: str | None = None,
) -> None:
    """The six problem-list ledgers' shared remaining-open view.

    Starts at the full list and steps down once per dated resolution, so the
    line answers "how much of this list is left" at any date. Rows resolved
    without a dateable year, and contested or partial rows, never move the
    line; a thin stacked bar at the snapshot date splits the terminal
    remainder into open, claimed, contested / partial / vague, and
    resolved-undated, so what the endpoint hides is drawn rather than only
    footnoted.

    A ``claimed`` row — a resolution announced but not yet published,
    refereed or accepted by the list's steward, with the announcement year
    in ``resolved_year`` — does not move the drawn line either. It does move
    the tentative line written beside the PNG for the comparison page, which
    steps down at the claim year as if the claim held.

    ``ai_problem`` marks one row's resolution step in the AI red, the same
    hand-set argument the folder's dated-resolutions chart takes: these CSVs
    carry no agent column, so the attribution lives in the figure code where a
    reviewer can see it.
    """
    rows = read_csv(csv_path)
    name = rows[0]["list_name"]
    list_year = int(rows[0]["list_year"])
    total = len(rows)
    dated = sorted(
        ((int(row["resolved_year"]), row)
         for row in rows
         if row["status"] == "resolved" and row["resolved_year"]),
        key=lambda item: (item[0], item[1]["problem_id"]),
    )
    undated = sum(
        row["status"] == "resolved" and not row["resolved_year"] for row in rows
    )
    claimed = sorted(
        ((int(row["resolved_year"]), row)
         for row in rows
         if row["status"] == "claimed" and row["resolved_year"]),
        key=lambda item: (item[0], item[1]["problem_id"]),
    )
    open_count = sum(row["status"] == "open" for row in rows)
    other = total - len(dated) - undated - len(claimed) - open_count
    start = min([list_year, *(year for year, _ in dated)])
    xs = [float(start)]
    ys = [float(total)]
    remaining = total
    ai_step: tuple[float, float, str] | None = None
    for year, row in dated:
        remaining -= 1
        xs.append(float(year))
        ys.append(float(remaining))
        if ai_problem is not None and row["problem_id"] == ai_problem:
            ai_step = (float(year), float(remaining), row["short_name"])
    parts = [f"{open_count} open"]
    if claimed:
        parts.append(f"{len(claimed)} claimed, unverified")
    if undated:
        parts.append(f"{undated} resolved undated")
    if other:
        parts.append(f"{other} contested / partial / vague")
    note = (f"{remaining} of {total} rows lack a dated resolution: "
            + ", ".join(parts))
    # The tentative line: the same staircase with every claim honoured at
    # its announcement year. Drawn nowhere here; the comparison page offers it.
    tentative = None
    if claimed:
        steps = sorted([(year, "resolved") for year, _ in dated]
                       + [(year, "claimed") for year, _ in claimed])
        t_xs, t_ys, left = [float(start)], [float(total)], total
        for year, _ in steps:
            left -= 1
            t_xs.append(float(year))
            t_ys.append(float(left))
        tentative = [("", t_xs, t_ys)]

    remaining_chart(
        out_path,
        title=name,
        subtitle="Scored rows minus cumulative dated resolutions; "
                 "undated statuses do not move the line",
        ylabel="Rows without a dated resolution",
        xs=xs,
        ys=ys,
        source_label=rows[0]["source"],
        source_url=sorted({row["source"] for row in rows})[0],
        built_by=built_by,
        note=note,
        tentative=tentative,
    )
