"""Extract monthly forecasts for selected series from every STEO vintage workbook.
Usage: python -I extract.py RAW_DIR OUT_CSV [XLRD_PATH]
Output long table: vintage, series, month, value, is_hist (month <= vintage-1 month, STEO's 'last historical month').
"""
import sys, os, re, glob, csv, datetime as dt
raw, out = sys.argv[1], sys.argv[2]
if len(sys.argv) > 3: sys.path.append(sys.argv[3])
import openpyxl
SERIES = {"WTIPUUS", "BREPUUS", "NGHHMCF", "COPRPUS", "PATCPUSX", "NGPRPUS", "NGTCPUS", "NGWGPUS"}
MON = ["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"]
MONC = [m.capitalize() for m in MON]

def sheets_xlsx(fn):
    wb = openpyxl.load_workbook(fn, read_only=True, data_only=True)
    for ws in wb.worksheets:
        yield ws.title, [list(r) for r in ws.iter_rows(values_only=True)]

def sheets_xls(fn):
    import xlrd
    wb = xlrd.open_workbook(fn)
    for ws in wb.sheets():
        yield ws.name, [ws.row_values(i) for i in range(ws.nrows)]

rows_out, log = [], []
for fn in sorted(glob.glob(os.path.join(raw, "*_base.xls*"))):
    b = os.path.basename(fn); m = re.match(r"([a-z]{3})(\d{2})_base", b)
    vy, vm = 2000 + int(m.group(2)), MON.index(m.group(1)) + 1
    try:
        sh = list((sheets_xlsx if fn.endswith("x") else sheets_xls)(fn))
    except Exception as e:
        log.append(f"{b}: open failed {e}"); continue
    d = dict(sh)
    beg = None
    for r in d.get("Dates", []):
        if r and isinstance(r[0], str) and r[0].startswith("Table Beginning Year"):
            v = r[3] if len(r) > 3 else None
            if isinstance(v, (int, float)) and v > 1990: beg = int(v)
    if beg is None:
        log.append(f"{b}: no Table Beginning Year; assuming vintage year-4"); beg = vy - 4
    found = set()
    for name, rows in sh:
        if name in ("Dates", "Contents"): continue
        # locate month header row: a row where 'Jan'..'Dec' appear consecutively
        hdr = None
        for i, r in enumerate(rows[:12]):
            cells = [str(x).strip() if x is not None else "" for x in r]
            for j in range(len(cells) - 11):
                if cells[j:j+12] == MONC: hdr = (i, j); break
            if hdr: break
        months = None
        if not hdr:
            # pre-2005-style analysis workbooks: a 'DATEX' row holding yyyymm codes
            for i, r in enumerate(rows[:12]):
                if r and str(r[0]).strip() == "DATEX":
                    months = {k: (int(v) // 100, int(v) % 100) for k, v in enumerate(r) if isinstance(v, float) and 190001 < v < 210012 and 1 <= int(v) % 100 <= 12}
                    i0 = i; break
            if not months: continue
        else:
            i0, c0 = hdr
        if months is None:
            cells = [str(x).strip() if x is not None else "" for x in rows[i0]]
            nmon = 0
            while c0 + nmon < len(cells) and cells[c0 + nmon] == MONC[nmon % 12]: nmon += 1
            months = {c0 + k: (beg + k // 12, k % 12 + 1) for k in range(nmon)}
        for r in rows[i0+1:]:
            sid = str(r[0]).strip() if r and r[0] is not None else ""
            if sid in SERIES and sid not in found:
                found.add(sid)
                for col, (yy, mm) in months.items():
                    v = r[col] if col < len(r) else None
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        is_hist = (yy, mm) < (vy, vm)
                        rows_out.append([f"{vy}-{vm:02d}", sid, f"{yy}-{mm:02d}", v, int(is_hist), name])
    missing = SERIES - found
    log.append(f"{b}: beg={beg} found={len(found)} missing={sorted(missing)}")
with open(out, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["vintage", "series", "month", "value", "is_hist", "sheet"]); w.writerows(rows_out)
print("\n".join(log)); print("rows", len(rows_out))
