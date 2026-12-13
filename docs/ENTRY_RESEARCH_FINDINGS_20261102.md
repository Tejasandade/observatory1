# Entry and forecast evidence · 2 November 2026

The expanded study does **not** establish a broadly profitable entry engine.
Its main value is exposing weaknesses hidden by the earlier 1,800-candle samples.
News qualification is now implemented and deployed separately; it does not
convert these historical results into profitable signals.

## What was completed

The compact replay processed 305,449 frozen native candles across BTC and PAXG,
each at 1m, 5m, 15m, 1h, 4h and 1d. Four previously defined policies ran separate
full trade paths, retaining the original entry/exit rules, spread, slippage and
declared round-trip costs. The baseline resolved 977 modeled paths. Across all
four related policies there were 1,552 resolved evaluations; these are not
independent trades or a combined portfolio. The sequential study took 867 seconds.

Inputs, source provenance, code hashes, pre-run definitions and all trade paths
are in `artifacts/extended-entries-20261102`. The complete report checksum is
`66f152c30e374dd69928d19523e27cd15964bc63276c0f34f7fdee56cc25846e`.

| Asset | Frame | Resolved baseline paths | Mean after-cost R |
|---|---:|---:|---:|
| PAXG | 1m | 24 | -0.245 |
| PAXG | 5m | 293 | -0.128 |
| PAXG | 15m | 132 | -0.144 |
| PAXG | 1h | 32 | -0.457 |
| PAXG | 4h | 12 | -0.233 |
| PAXG | 1d | 1 | -1.000 |
| BTC | 1m | 6 | -0.116 |
| BTC | 5m | 178 | -0.454 |
| BTC | 15m | 228 | -0.376 |
| BTC | 1h | 53 | -0.294 |
| BTC | 4h | 12 | +0.147 |
| BTC | 1d | 6 | -0.604 |

R includes price risk plus declared additional cost. These are assumed next-open
fills on final stored revisions, with current cost scenarios applied historically.
Funding and actual historical execution are unknown. Overlapping timeframes,
different price periods and tiny cohorts cannot be pooled into an accuracy claim.
The maximum 1m history was bounded at 25,000 candles and other frames at 75,000
to protect laptop memory. Already inspected prices are development data.

## What the results change

For PAXG 5m, the baseline has modest positive average gross R (+0.117) but negative
net R (-0.128). Cost relative to structural risk is a material problem. BTC's
larger 5m and 15m baselines are negative even before additional costs; cheaper
execution alone would not repair that signal weakness.

The PAXG 15m higher-frame/cost policy is a specific research lead. It requires
four fresh completed higher-frame closes to align with the entry and additional
cost no greater than 25% of price risk. It produced:

| Segment | Resolved | Mean net R |
|---|---:|---:|
| First 60% development | 31 | +0.146 |
| Following 20% diagnostic | 14 | +0.041 |
| Latest 20% diagnostic | 9 | +0.550 |
| Whole inspected sample | 54 | +0.186 |
| Same paths, double-cost sensitivity | 54 | +0.055 |

The later segments are too small for the declared minimum. Multiple related
policies and markets were tested, and these periods were already exposed.
This lead has not been promoted or described as a proven edge. PAXG 5m's
near-break-even higher-frame variant lost in its middle segment; it is not a
consistent improvement.

## Forecasts and release status

The separate fixed calibration trial resolved 192 endpoints from 96 forecast
origins across four asset/interval cohorts and two targets, over one UTC day.
It did not demonstrate consistent improvement. No new forecast model was
promoted, and dependable next-candle direction/full-path accuracy is unestablished.
Its independent recovery archive verifies without the production journal.

The engineering improvements are real: shared per-account entry/watch/Telegram
eligibility, official release protection, usable BLS/FOMC schedules, post-news
market-data/spread checks, source-health reporting and lower-memory offline
research. The final combined affected suite passed 149 tests, with desktop/mobile
browser proof for the news controls. Live order execution remains disabled.

The next strategy milestone is a precisely frozen cost-aware candidate with
independent outcome evidence and realistic execution/funding checks. A larger
percentage display or more indicator agreement cannot supply that evidence.
Predictive news-surprise features still need timestamped actual/consensus/revision
data; free RSS supplies publication context and protection. Always-on hosting,
broker-verified accounts and a full off-machine restore remain separate gaps.
