"""Parse U.S. corn / soybean / wheat production & yield forecasts from WASDE text releases.
Usage: python -I parse.py RAW_TXT_DIR OUT_DIR [XLS_FLATTENED_TXT_DIR]
RAW_DIR holds the .txt files fetched by download.sh (named <esmis path with / -> _>).
"""
import sys, os, re, glob, csv
import pandas as pd
raw, out = sys.argv[1], sys.argv[2]
MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"]
TABLES = {  # crop: (title regex, block-start regex or None, units)
    "corn": (r"U\.S\. Feed Grain and Corn Supply and Use", r"^\s*CORN\b", "million bushels"),
    "soybeans": (r"U\.S\. Soybeans and Products Supply and Use", None, "million bushels"),
    "wheat": (r"U\.S\. Wheat Supply and Use", None, "million bushels"),
}
NUM = re.compile(r"(?<![\w/])-?\d[\d,]*\.?\d*(?![\w/])")
recs, log = [], []
files = sorted(glob.glob(os.path.join(raw, "*.txt"))) + (sorted(glob.glob(os.path.join(sys.argv[3], "*.txt"))) if len(sys.argv) > 3 else [])
for fn in files:
    b = os.path.basename(fn)
    if re.search(r"cotton|announce|news|readme|special", b, re.I): continue
    txt = open(fn, encoding="latin-1").read().splitlines()
    # release month/year and WASDE number
    num = None; ym = None
    for line in txt[:400]:
        m = re.search(r"WASDE\s*-\s*(\d{3})\s*-\s*\d+\s+(" + "|".join(MONTHS) + r")\s+(\d{4})", line)
        if m: num, ym = int(m.group(1)), (int(m.group(3)), MONTHS.index(m.group(2)) + 1); break
        m = re.search(r"WASDE\s*-\s*(\d{3})\s*-", line)
        if m and num is None: num = int(m.group(1))
    if ym is None:
        for line in txt[:400]:
            m = re.match(r"^\s*(" + "|".join(MONTHS) + r")\s+(\d{4})\s*$", line)
            if m: ym = (int(m.group(2)), MONTHS.index(m.group(1)) + 1); break
    m = re.search(r"wasde-(\d{2})-(\d{2})-(\d{4})", b)
    if ym is None and m: ym = (int(m.group(3)), int(m.group(1)))
    m2 = re.search(r"wasde(\d{2})(\d{2})(v\d)?\.txt$", b)
    if ym is None and m2: ym = (2000 + int(m2.group(2)), int(m2.group(1)))
    if ym is None: log.append(f"{b}: no date"); continue
    for crop, (title, blk, units) in TABLES.items():
        idx = [i for i, l in enumerate(txt) if re.search(title, l)]
        if not idx: log.append(f"{b}: {crop} table missing"); continue
        i0 = idx[0]
        seg = txt[i0:i0 + 70]
        hdr_years = []
        for l in seg[:8]:
            hdr_years += [int(y[:4]) for y in re.findall(r"\b(\d{4}/\d{2})\b", l)]
        if not hdr_years: log.append(f"{b}: {crop} no header years"); continue
        ymax = max(hdr_years)
        start = 0
        if blk:
            s = [k for k, l in enumerate(seg) if re.search(blk, l)]
            if not s: log.append(f"{b}: {crop} block missing"); continue
            start = s[0]
        for item, pat in [("production", r"^\s*Production\b"), ("yield", r"^\s*Yield")]:
            ln = next((seg[k] for k in range(start, len(seg)) if re.search(pat, seg[k])), None)
            if ln is None: continue
            body = ln.split(":", 1)[1] if ":" in ln else re.sub(r"^\s*[A-Za-z][A-Za-z .&/()-]*?(\s{2,}|$)", "", ln, count=1)
            vals = [float(v.replace(",", "")) for v in NUM.findall(body)]
            if len(vals) < 3: log.append(f"{b}: {crop} {item} only {len(vals)} vals"); continue
            # columns: [ymax-2 (no label), ymax-1 Est., (ymax prev month), ymax this month]
            recs.append(dict(release=f"{ym[0]}-{ym[1]:02d}", wasde_no=num, file=b, crop=crop, item=item,
                             my_this=ymax, value_this=vals[-1], my_est=ymax - 1, value_est=vals[1],
                             my_first=ymax - 2, value_first=vals[0], n_cols=len(vals),
                             units=units if item == "production" else "bushels/acre"))
df = pd.DataFrame(recs)
# one record per release month: prefer revised versions (v2, R1) over ORIG
df["pref"] = (df.file.str.contains(r"v\d\.txt|R\d", regex=True).astype(int) - df.file.str.contains("ORIG").astype(int)
              - 2 * df.file.str.contains("_fromxls").astype(int))
df = df.sort_values(["release", "crop", "item", "pref"]).groupby(["release", "crop", "item"]).tail(1)
os.makedirs(out, exist_ok=True)
df.drop(columns="pref").to_csv(f"{out}/wasde_parsed_releases.csv", index=False)
print("\n".join(log[:40])); print("log lines", len(log)); print("releases", df.release.nunique(), df.release.min(), df.release.max())
