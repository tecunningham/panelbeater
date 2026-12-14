#!/usr/bin/env python3
"""Offline deterministic build for /datasets/algorithms-nanogpt/.

Inputs (both under sources/):
  README.md        KellerJordan/modded-nanogpt README, fetched from
                   raw.githubusercontent.com. Its Track 1 record table gives
                   record number, record time (minutes) and date. A record
                   number listed again later in the table is a re-timing.
  annotations.csv  Hand coding layered on top: who/what produced each record
                   (agent, ai_system, note, from the README prose, PR and merge
                   commit evidence named in `note`), notes on re-timings, and
                   open-PR claims (kind claim/pending) read from the GitHub
                   pull-request list. Nothing here overrides a time or date.

Writes data.csv with columns record,kind,date,minutes,agent,ai_system,note.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIELDS = ["record", "kind", "date", "minutes", "agent", "ai_system", "note"]
ROW = re.compile(r"(?m)^(\d+) \| ([\d.]+) minutes \|.*?\| (\d\d)/(\d\d)/(\d\d) \|")


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    readme = (HERE / "sources/README.md").read_text(encoding="utf-8")
    track1 = readme.split("| # | Record time", 2)[1]
    with open(HERE / "sources/annotations.csv", encoding="utf-8") as f:
        notes = list(csv.DictReader(f))
    by_key = {(a["record"], a["kind"], a["date"]): a for a in notes}

    out, seen = [], set()
    for n, minutes, mm, dd, yy in ROW.findall(track1):
        kind = "retiming" if n in seen else "record"
        seen.add(n)
        date = f"20{yy}-{mm}-{dd}"
        a = by_key.get((n, kind, date), {})
        out.append({"record": n, "kind": kind, "date": date,
                    "minutes": minutes if "." in minutes else f"{minutes}.0",
                    "agent": a.get("agent") or "human",
                    "ai_system": a.get("ai_system", ""), "note": a.get("note", "")})
    out += [a for a in notes if a["kind"] in ("claim", "pending")]

    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS, lineterminator="\n")
    w.writeheader()
    w.writerows({k: r.get(k, "") for k in FIELDS} for r in out)
    (out_dir / "data.csv").write_text(buf.getvalue(), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    build(ap.parse_args().out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
