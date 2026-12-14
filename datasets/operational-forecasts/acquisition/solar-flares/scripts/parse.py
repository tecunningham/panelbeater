#!/usr/bin/env python3
"""Parse SWPC daily RSGA files and daily event lists into the schema of the
replication CSV (ML-Space-Weather/solar_flare_verification,
preprocess_data.ipynb), using the same conventions:

  * Date = date in the RSGA filename (YYYYMMDDRSGA.txt). The report is issued
    at 2200 UTC on Date; section "III. Event probabilities" gives Class M and
    Class X probabilities (percent) for day 1/2/3 = Date+1, Date+2, Date+3 (UTC).
  * M_true/X_true on Date = 1 if the SWPC edited event list for Date
    (YYYYMMDDevents.txt, events with Begin time on that UTC day) contains a line
    with 'XRA' whose text after 'XRA' contains the letter 'M' (resp. 'X');
    0 if the file says 'NO EVENT REPORTS.' or has no such line; missing if the
    events file is missing.  (The replication then overrode this with the ASR
    catalogue (Berretti et al. 2025) for 2002-2024 on days with any ASR event;
    ASR is not available after 2024, see NOTES.md.)

Extra diagnostic columns (not in the replication CSV):
  M_strict/X_strict : class letter parsed from the Particulars token after '1-8A'
  xra_obs           : set of observing satellites on XRA lines (e.g. G16;G18)
  max_xra_class     : largest XRA class of the day
  rsga_issued, events_created : header timestamps

Usage: python3 -I parse.py RSGA_DIR EVENTS_DIR OUT_CSV
"""
import csv, re, sys
from datetime import datetime
from pathlib import Path

def parse_rsga(path):
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    issued = next((l.split(":", 2)[2].strip() for l in lines if l.startswith(":Issued:")), "")
    for i, line in enumerate(lines):
        if line.strip().lower().startswith("iii.  event probabilities"):
            m_line, x_line = lines[i + 1].strip(), lines[i + 2].strip()
            if not (m_line.lower().startswith("class m") and x_line.lower().startswith("class x")):
                return None, issued, "unexpected format"
            m, x = m_line.split()[2].split("/"), x_line.split()[2].split("/")
            if len(m) != 3 or len(x) != 3:
                return None, issued, "unexpected number of values"
            return [int(v) for v in m + x], issued, ""
    return None, issued, "no event probabilities block"

CLS = re.compile(r"^([ABCMX])(\d+(\.\d+)?)$")

def parse_events(path):
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    created = next((l.split(":", 2)[2].strip() for l in lines if l.startswith(":Created:")), "")
    if any("NO EVENT REPORTS." in l.upper() for l in lines):
        return dict(M=0, X=0, Ms=0, Xs=0, obs="", maxc="", created=created)
    m = x = ms = xs = 0
    obs, best = set(), None
    for l in lines:
        if "XRA" not in l:
            continue
        after = l.split("XRA", 1)[-1]
        m |= "M" in after
        x |= "X" in after
        toks = l.split()
        try:
            k = toks.index("XRA")
            obs.add(toks[k - 2])
            c = CLS.match(toks[k + 2])
        except (ValueError, IndexError):
            c = None
        if c:
            ms |= c.group(1) == "M"
            xs |= c.group(1) == "X"
            val = "ABCMX".index(c.group(1)) * 100 + float(c.group(2))
            if best is None or val > best[0]:
                best = (val, toks[k + 2])
    return dict(M=int(m), X=int(x), Ms=int(ms), Xs=int(xs), obs=";".join(sorted(obs)),
                maxc=best[1] if best else "", created=created)

def main(rsga_dir, events_dir, out_csv):
    rows = {}
    for p in sorted(Path(rsga_dir).glob("*RSGA.txt")):
        if not re.fullmatch(r"\d{8}RSGA\.txt", p.name, re.I):  # same filename rule as replication
            continue
        d = datetime.strptime(p.name[:8], "%Y%m%d").date().isoformat()
        probs, issued, err = parse_rsga(p)
        rows.setdefault(d, {})["rsga_issued"] = issued
        if probs:
            rows[d].update(zip(["M_24", "M_48", "M_72", "X_24", "X_48", "X_72"], probs))
        else:
            rows[d]["parse_error"] = err
    for p in sorted(Path(events_dir).glob("*events.txt")):
        if not re.fullmatch(r"\d{8}events\.txt", p.name):
            continue
        d = datetime.strptime(p.name[:8], "%Y%m%d").date().isoformat()
        e = parse_events(p)
        rows.setdefault(d, {}).update(M_true=e["M"], X_true=e["X"], M_strict=e["Ms"], X_strict=e["Xs"],
                                      xra_obs=e["obs"], max_xra_class=e["maxc"], events_created=e["created"])
    cols = ["Date", "M_24", "M_48", "M_72", "X_24", "X_48", "X_72", "M_true", "X_true",
            "M_strict", "X_strict", "xra_obs", "max_xra_class", "rsga_issued", "events_created", "parse_error"]
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, cols, lineterminator="\n")
        w.writeheader()
        for d in sorted(rows):
            w.writerow({"Date": d, **rows[d]})
    print(f"wrote {len(rows)} days to {out_csv}")

if __name__ == "__main__":
    main(*sys.argv[1:4])
