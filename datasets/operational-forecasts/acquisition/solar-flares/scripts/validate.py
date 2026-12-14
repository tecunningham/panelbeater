#!/usr/bin/env python3
"""Compare our parse of raw SWPC files with the replication CSV on overlapping days.

Usage: python3 -I validate.py PARSED_CSV REPLICATION_CSV [ASR_CSV] > report.txt
ASR_CSV = data/ASR/f_2002_2024.csv from Zenodo 10.5281/zenodo.16620803 (optional);
if given, the replication's ASR override is re-applied (abs_class_simple, by
tpeak date) to test that outcome differences are fully explained by ASR.
Also tests +-1 day shifts for both probabilities and outcomes.
"""
import csv, sys
from collections import defaultdict, Counter
from datetime import date, timedelta

P = ["M_24", "M_48", "M_72", "X_24", "X_48", "X_72"]

def load(p):
    with open(p) as f:
        return {date.fromisoformat(r["Date"]): r for r in csv.DictReader(f)}

def num(v):
    return None if v in ("", None) else float(v)

def main(parsed, repl, asr=None):
    a, b = load(parsed), load(repl)
    common = sorted(set(a) & set(b))
    print(f"overlap days: {len(common)} ({common[0]}..{common[-1]})")
    print(f"days in replication but not parsed: {[str(d) for d in sorted(set(b)-set(a)) if d>=common[0]]}")
    print(f"days parsed (in range) but not in replication: {[str(d) for d in sorted(set(a)-set(b)) if common[0]<=d<=common[-1]]}")
    for shift in (0, -1, 1):
        ok = n = 0
        for d in common:
            r2 = a.get(d + timedelta(days=shift))
            if not r2 or num(r2["M_24"]) is None:
                continue
            n += 1
            ok += all(num(r2[k]) == num(b[d][k]) for k in P)
        print(f"probabilities: shift {shift:+d} day: all-6 match {ok}/{n} = {ok/max(n,1):.4f}")
    mism = [d for d in common if num(a[d]["M_24"]) is not None and any(num(a[d][k]) != num(b[d][k]) for k in P)]
    for d in mism[:20]:
        print("  prob mismatch", d, [a[d][k] for k in P], [b[d][k] for k in P])
    asr_flags = {}
    if asr:
        by = defaultdict(set)
        with open(asr) as f:
            for r in csv.DictReader(f):
                if r.get("tpeak") and r.get("abs_class_simple"):
                    by[r["tpeak"][:10]].add(r["abs_class_simple"].upper())
        asr_flags = {date.fromisoformat(k): v for k, v in by.items()}
    for cls in ("M", "X"):
        for shift in (0, -1, 1):
            ok = n = 0
            for d in common:
                r2 = a.get(d + timedelta(days=shift))
                if not r2 or r2[cls + "_true"] == "":
                    continue
                n += 1
                ok += num(r2[cls + "_true"]) == num(b[d][cls + "_true"])
            print(f"{cls}_true (SWPC events only) shift {shift:+d}: match {ok}/{n} = {ok/max(n,1):.4f}")
        cnt = Counter()
        for d in common:
            if a[d][cls + "_true"] == "":
                continue
            ours = num(a[d][cls + "_true"])
            if asr:
                if d in asr_flags:
                    ours = float(cls in asr_flags[d]); src = "asr"
                else:
                    src = "swpc"
                cnt[(src, ours == num(b[d][cls + "_true"]))] += 1
            st = num(a[d][cls + "_strict"])
            cnt[("strict_vs_loose_same", st == num(a[d][cls + "_true"]))] += 1
        print(f"{cls}: {dict(cnt)}")
        diffs = [d for d in common if a[d][cls + "_true"] != "" and num(a[d][cls + "_true"]) != num(b[d][cls + "_true"])]
        print(f"{cls}_true SWPC-only vs replication disagreements: {len(diffs)}; "
              f"ours=1/repl=0: {sum(num(a[d][cls+'_true'])==1 for d in diffs)}, ours=0/repl=1: {sum(num(a[d][cls+'_true'])==0 for d in diffs)}")
        for d in diffs[:12]:
            print("   ", d, "ours", a[d][cls + "_true"], "max", a[d]["max_xra_class"], "repl", b[d][cls + "_true"],
                  "ASR classes", sorted(asr_flags.get(d, [])) if asr else "")

if __name__ == "__main__":
    main(*sys.argv[1:4])
