"""Flatten WASDE .xls workbooks (used for releases with no .txt on ESMIS, Oct 2010-Sep 2016) to text for parse.py.
Usage: python -I xls2txt.py XLS_DIR OUT_TXT_DIR XLRD_PATH
"""
import sys, os, glob
sys.path.append(sys.argv[3]); import xlrd
src, dst = sys.argv[1], sys.argv[2]; os.makedirs(dst, exist_ok=True)
for fn in sorted(glob.glob(os.path.join(src, "*.xls"))):
    wb = xlrd.open_workbook(fn, logfile=open(os.devnull, "w"))
    lines = []
    for ws in wb.sheets():
        for i in range(ws.nrows):
            cells = [str(c).strip() if not isinstance(c, float) else repr(c) for c in ws.row_values(i)]
            cells = [c for c in cells if c]
            if cells: lines.append("    ".join(cells))
    open(os.path.join(dst, os.path.basename(fn)[:-4] + "_fromxls.txt"), "w").write("\n".join(lines))
