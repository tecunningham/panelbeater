#!/usr/bin/env python3
"""Fetch the non-Elexon inputs (NESO data portal, DESNZ Energy Trends 6.1,
ukenergydata.co.uk skill.json) into OUTDIR, one sub-directory per source.

    python3 -I fetch_other.py OUTDIR

NESO resources are resolved through the CKAN API (package_show) so that new
yearly files are picked up; resource URLs redirect to signed R2 storage links.
The DESNZ URL is the edition current on 2026-12-14 (ET 6.1, September 2026);
newer editions get a new URL on
https://www.gov.uk/government/statistics/energy-trends-section-6-renewables
"""
import json
import os
import sys
import time
import urllib.request

UA = "panelbeater-forecast-research/1.0 (python urllib)"
NESO = "https://api.neso.energy/api/3/action/package_show?id="
DESNZ_ET61 = "https://assets.publishing.service.gov.uk/media/6aba724dfceb6fb3a65012d2/ET_6.1_SEP_26.xlsx"
SKILL = "https://www.ukenergydata.co.uk/data/series/el-windfor/skill.json"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def save(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(body)
    print(path, len(body))


def neso(out, pkg, sub, keep):
    meta = json.loads(get(NESO + pkg))["result"]
    for r in meta["resources"]:
        name = r["url"].rsplit("/", 1)[-1]
        if not keep(name):
            continue
        save(os.path.join(out, sub, name if name.endswith(".csv") else name + ".csv"), get(r["url"]))
        time.sleep(1)


def main():
    out = sys.argv[1]
    neso(out, "historic-demand-data", "neso_historic_demand",
         lambda n: n.startswith("demanddata") and any(str(y) in n for y in range(2016, 2031)))
    neso(out, "wind-bmu-boa-volumes", "neso_wind_boa", lambda n: n.startswith("boa_data_"))
    meta = json.loads(get(NESO + "day-ahead-wind-forecast"))["result"]
    hist = next(r for r in meta["resources"] if r["name"] == "Historic Day Ahead Wind Forecasts")
    save(os.path.join(out, "neso_da_wind", "historic_da_wind_forecast.csv"), get(hist["url"]))
    save(os.path.join(out, "desnz", "ET_6.1_SEP_26.xlsx"), get(DESNZ_ET61))
    save(os.path.join(out, "ukenergydata", "skill.json"), get(SKILL))


if __name__ == "__main__":
    main()
