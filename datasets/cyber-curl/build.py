#!/usr/bin/env python3
"""Offline deterministic build for /datasets/cyber-curl/.

Reads ONLY sources/vuln.json, the curl project's own OSV-format vulnerability
record (https://curl.se/docs/vuln.json), and writes data.csv: CVEs per
disclosure quarter, split by whether any FINDER credit carries an AI marker.

The finder-credit classifier reproduces the marker rules of lib/credits.py in
tecunningham/ai-discovery-data (classify() == "ai", i.e. explicit AI method OR
AI-lab/AI-security affiliation; "Claude"/"Codex" only from 2024 on). It is a
rule over the upstream text, not upstream data, so it lives here as code.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent

AI_AFFILIATION = re.compile(
    r"\banthropic\b|\bopenai\b|antaisecuritylab|aisle research|\baisle\b"
    r"|xbow|zeropath|autonomous code security", re.I)
EXPLICIT_AI_METHOD = re.compile(
    r"\bgpt\b|big sleep|mythos|\bgemini\b|\bLLM\b|\bagent\b|using AI\b", re.I)
CLAUDE = re.compile(r"\bclaude\b", re.I)
CODEX = re.compile(r"\bcodex\b", re.I)
CLAUDE_AS_NAME = re.compile(r"\bnadav claude cohen\b", re.I)


def is_ai(finder: str, year: int) -> bool:
    method = bool(EXPLICIT_AI_METHOD.search(finder) or (
        (CLAUDE.search(CLAUDE_AS_NAME.sub("", finder)) or CODEX.search(finder))
        and year >= 2024))
    return method or bool(AI_AFFILIATION.search(finder))


def finders(entry: dict) -> list[str]:
    """FINDER credits, rejoining upstream's parenthesis-split fragments."""
    raw = [c["name"].strip() for c in entry.get("credits", [])
           if c.get("type") == "FINDER" and c.get("name")]
    merged, pending = [], ""
    for name in raw:
        cand = f"{pending}, {name}" if pending else name
        if cand.count("(") > cand.count(")"):
            pending = cand
            continue
        merged.append(cand)
        pending = ""
    if pending:
        merged.append(pending)
    return merged


def build(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = json.loads((HERE / "sources/vuln.json").read_text(encoding="utf-8"))
    per_q: dict[str, Counter] = defaultdict(Counter)
    for e in entries:
        pub = e.get("published") or ""
        if not pub[:4].isdigit():
            continue
        year, month = int(pub[:4]), int(pub[5:7])
        b = per_q[f"{year}-Q{(month - 1) // 3 + 1}"]
        b["total"] += 1
        ai = any(is_ai(f, year) for f in finders(e))
        b["ai_attributed" if ai else "other_attributed"] += 1
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["quarter", "total", "ai_attributed", "other_attributed"])
    for q in sorted(per_q):
        b = per_q[q]
        w.writerow([q, b["total"], b["ai_attributed"], b["other_attributed"]])
    (out_dir / "data.csv").write_text(buf.getvalue(), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, default=HERE)
    build(ap.parse_args().out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
