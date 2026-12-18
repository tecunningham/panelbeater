# capex.csv / topline.csv: re-sourcing report

Scope: `capex.csv` (all five series) and `topline.csv` (Big-4 capex, Nvidia data-center
revenue, US data-center construction). The OpenAI + Anthropic series is derived elsewhere and is
not covered here. Network step: `acquisition/fetch_capex.py`. Derivation (offline, deterministic,
stdlib and openpyxl): `derive/capex.py`, `derive(src)` returning `{"capex": [...], "topline": [...]}`.

## What was fetched (retrieved 2026-12-18)

| group | files | publisher / URL |
|---|---|---|
| `sources/upstream/sec/` | 5 XBRL companyconcept JSONs | data.sec.gov: Amazon `PaymentsToAcquireProductiveAssets`; Alphabet, Microsoft, Meta, Oracle `PaymentsToAcquirePropertyPlantAndEquipment` (the URLs listed in capex.json's `sources`) |
| `sources/upstream/nvidia/` | 19 press-release HTML pages, Q1 FY2023 to Q3 FY2027 (0.27 to 0.46 MB each) | nvidianews.nvidia.com quarterly results releases |
| `sources/upstream/census/` | `privsatime.xlsx` (release of 1 Dec 2026) | census.gov C30, private construction, SAAR |

Each group has a `sources.json` with filename, url, retrieved_at, sha256, bytes, content_type,
license and notes. All files are stored as downloaded. None needed compacting.

These sources were unreachable or unusable:
- **Nvidia CFO commentaries** (the source the chart cites) are on www.sec.gov/Archives, which
  returns 403 to clients that do not send a contact address. investor.nvidia.com also returns 403.
  The press releases give the same quarterly Data Center figure, but rounded: to $0.01B up to
  FY2024 and to $0.1B from FY2025. The commentaries give it in $ millions.
- **Nvidia XBRL** (data.sec.gov companyfacts, CIK 0001045810) has no Data Center figure. Data
  Center is a market platform rather than a reportable segment, so it exists only as a
  dimensional fact, and the companyfacts API omits dimensional facts.

## Method

- **Company capex.** For each (start, end) duration, take the value from the most recently
  filed filing, since later filings restate comparatives. A quarter's value is the 3-month fact
  if one was reported. Otherwise it is the n-month year-to-date figure less the (n-3)-month
  year-to-date figure with the same fiscal-year start. Every fourth quarter is therefore the
  10-K annual figure less the 9-month YTD.
  - Dates are the reported period end. That is a calendar quarter end for every company except
    Oracle, whose quarters end in Feb, May, Aug and Nov, as in the old chart.
  - Coverage is quarters ending on or after 2022-01-01.
  - `period` holds the fiscal quarter, with the fiscal year named by its end year (for example
    Microsoft 2026-09-30 is `FY2027 Q1`).
  - `note` names the differencing used, and is empty for directly reported quarters.
- **Big-4 capex**: 4 × (Amazon + Alphabet + Microsoft + Meta), for quarters where all four are
  available.
- **Nvidia data-center revenue**: 4 × the "Data Center … quarter revenue was $X billion" figure
  from each release's highlights. The parser checks that the quarter's ordinal matches the
  release. Each value is dated at the last day of the nominal fiscal-quarter month (Apr, Jul,
  Oct or Jan), the same convention as the old chart. `period` holds the fiscal quarter.
- **US data-center construction**: the Census "Data center" column of sheet "Private SA",
  converted from $ millions to $B, monthly from 2022-01 and dated the 15th. The note flags
  months the release marks preliminary (p) or revised (r).
- `is_estimate` is `false` for every row.

## Comparison with the current CSVs

Overall:
- Every overlapping point agrees to within the old chart's display rounding. Absolute
  differences are at most $0.05B for the company series and the construction series, $0.47B for
  annualized Big-4 capex, and $0.2B for annualized Nvidia revenue.
- No value differs for any reason other than rounding.
- The new data adds one row and drops none.
- Meta restated its 2022 to 2023 capex in later filings. Its Q4 2022 figure was originally $9.043B
  in the FY2022 10-K and is now $8.798B. The old chart already used the restated values, and so
  does the new derivation (latest-filed rule).

### capex.csv (95 old points, 96 new)

**Row added:** Oracle 2026-11-30 (FY2027 Q2) = 30.825. Oracle's 10-Q for that quarter was filed
on 2026-12-15, after the chart's snapshot.

**Differences > 0.5%.** Every one comes from the old values being rounded to $0.1B, which is
proportionally large for small quarters:

| series | date | old | new | diff | how new value is derived |
|---|---|---|---|---|---|
| Alphabet | 2023-09-30 | 8.1 | 8.055 | −0.56% | 9m YTD − 6m YTD |
| Meta | 2022-03-31 | 5.4 | 5.441 | +0.76% | reported quarter |
| Meta | 2023-06-30 | 6.1 | 6.134 | +0.56% | 6m − 3m |
| Meta | 2024-09-30 | 8.3 | 8.258 | −0.51% | 9m − 6m |
| Microsoft | 2022-03-31 | 5.3 | 5.34 | +0.75% | reported quarter |
| Oracle | 2022-05-31 | 1.4 | 1.423 | +1.64% | 12m − 9m |
| Oracle | 2022-08-31 | 1.7 | 1.719 | +1.12% | reported quarter |
| Oracle | 2022-11-30 | 2.4 | 2.435 | +1.46% | 6m − 3m |
| Oracle | 2023-02-28 | 2.6 | 2.628 | +1.08% | 9m − 6m |
| Oracle | 2023-05-31 | 1.9 | 1.913 | +0.68% | 12m − 9m |
| Oracle | 2023-08-31 | 1.3 | 1.314 | +1.08% | reported quarter |
| Oracle | 2023-11-30 | 1.1 | 1.08 | −1.82% | 6m − 3m |
| Oracle | 2024-02-29 | 1.7 | 1.674 | −1.53% | 9m − 6m |
| Oracle | 2024-11-30 | 4.0 | 3.97 | −0.75% | 6m − 3m |
| Oracle | 2025-02-28 | 5.9 | 5.862 | −0.64% | 9m − 6m |

Each absolute difference is at most $0.05B.

### topline.csv (96 non-OpenAI+Anthropic points, 96 new, same dates)

**No differences > 0.5%.** The largest relative differences in each series are:
- **Big-4 capex**: 0.24%. The old values were rounded to $1B. For example, 2025-12-31 was 475
  and is now 474.528.
- **Nvidia data-center revenue**: 0.26%. The old values come from the CFO commentaries in $
  millions; the new ones come from the press releases, rounded to $0.1B per quarter. For
  example, 2026-04-30 was 301.0 and is now 300.8, which is 4 × $75.2B.
- **US data-center construction**: 0.38%, from the old values being rounded to $0.1B. For
  example, 2025-06-15 was 46.9 and is now 46.85.

The Census values match the 1 Dec 2026 release exactly. A later Census release will revise the
latest months.
