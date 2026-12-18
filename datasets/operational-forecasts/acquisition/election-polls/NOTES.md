# Election polls and poll-average markets

Retrieved 2026-12-16. Two derived tables, both read through a browser because the build environment cannot reach the hosts. **No upstream originals are archived here**; the scripts in `scripts/` reproduce each table when pasted into a browser console on the page named at the top of the script. Column sums were compared between the browser and the committed CSVs after writing.

## German election polls (`data/german_polls_election_summary.csv`)

- **Polls:** dawum.de API, `https://api.dawum.de/` (ODC Open Database License; database last updated 2026-12-15). 4,041 polls from 22 institutes for the Bundestag, 16 state parliaments and the European Parliament, 2017-01 to 2026-12.
- **Results:** wahlrecht.de result tables, `https://www.wahlrecht.de/ergebnisse/<parliament>.htm` (index at `https://www.wahlrecht.de/ergebnisse/index.htm`).
- **Election dates:** typed into the script. Each was matched to a result column for that year on the wahlrecht page. Checked 2026-12-18: all 33 state election dates match the election rows ("Landtagswahl am …") of wahlrecht's poll pages `https://www.wahlrecht.de/umfragen/landtage/<state>.htm`, and the 2021 and 2025 Bundestag and 2019 and 2024 European dates match wahlrecht's result pages. The 2017 Bundestag date (24 September) is not printed on those pages and was not checked there.
- **Forecasts scored:** for each election, the last poll from each institute published 1 to 21 days before polling day. Eight party families: CDU/CSU, SPD, Greens, FDP, Left, AfD, Free Voters, BSW. One observation is one poll's figure for one party.
- **Columns:** `n_polls` institutes, `n_obs` poll-party observations, `mae_poll` mean absolute error in percentage points, `mae_prev` the error of the party's share at the previous election to the same parliament on the same observations (zero for a party that did not stand), `mean_lag_days` mean days from publication to the election.
- **Coverage:** 38 elections, 2017-03 to 2026-09, 1,227 observations. By year: 162, 59, 135, 36, 224, 130, 126, 132, 103, 120.
- **Hamburg 2025-03-02:** wahlrecht's result table for Hamburg still stopped at 2020 on 2026-12-18, so the result (CDU 19.8, SPD 33.5, Greens 18.5, FDP 2.3, Left 11.2, AfD 7.5, BSW 1.8) is typed into the script from the election row of `https://www.wahlrecht.de/umfragen/landtage/hamburg.htm`. Four institutes polled in the window (Wahlkreisprognose, INSA, Forschungsgruppe Wahlen, Infratest dimap), 26 observations. Added 2026-12-18; a rerun of the script reproduced every other row unchanged (dawum database last updated 2026-12-15).
- The dashboard pools observations within a calendar year.

## Kalshi weekly RCP approval markets (`data/kalshi_rcp_approval_weekly.csv`)

- **Source:** Kalshi public API, series `KXAPRPOTUS` (tickers `APRPOTUS-…` before 2025). Event list: `https://api.elections.kalshi.com/trade-api/v2/events?series_ticker=KXAPRPOTUS`. Markets: `/markets` and `/historical/markets` with `series_ticker=KXAPRPOTUS`. Hourly quotes: `/series/KXAPRPOTUS/markets/<ticker>/candlesticks` and `/historical/markets/<ticker>/candlesticks`. Human-readable page: `https://kalshi.com/markets/kxaprpotus`.
- **Target:** the RealClearPolitics presidential job-approval average on Friday (Biden to January 2025, Trump after).
- **Read:** 270 events from 2021-12 to 2026-12, 2,082 contracts, hourly quotes for all but one.
- **Kept:** 224 weekly events from 2022-04-15 to 2026-12-11 that were open 4.5 to 8.5 days, had at least six price bins and have settled. Earlier events were one to three threshold contracts, which do not give a median.
- **Columns:** `realized` settled value; `exact` is 0 where Kalshi recorded only the winning 0.3-point bin and the midpoint is used (15 weeks, all in 2026); `prev_realized` the settled value 6 to 8 days earlier; `median_h24`, `median_h72`, `median_h144` the market-implied median 24, 72 and 144 hours before settlement, blank when a bin had no quote, quotes summed outside 0.6 to 1.6, or the mean bid-ask spread exceeded 15 cents.
- **Median:** mid-quotes of all bins normalised to sum to one, linear interpolation within the median bin.
- **Dashboard series:** 72-hour median against `prev_realized`, by month, months with at least three scored weeks. `25JAN24` is dropped because it straddles the change of president.
- **Caveat on the baseline:** the previous Friday's value is four days older than the 72-hour quote. At 144 hours, where both use nearly the same information, the yearly ratio of market error to no-change error is 0.92, 0.87, 0.95, 1.10 and 0.96 for 2022 to 2026, but only 8 to 26 weeks a year have usable quotes before 2026.
- **Gaps:** weeks without a multi-bin event in February to April and July to August 2025.

## Also available, not collected

Kalshi weekly markets on the FiveThirtyEight approval average (`538APPROVE`, `KX538APPROVE`, 2022 to early 2025), the VoteHub approval average and generic ballot (`KXTRUMPVH`, `KXVHGCB`), and daily RCP approval (`KXTRUMPAPPROVE`, from October 2026).
