# All chart interval forecasting — release 48

For the subsequent PAXG 5m conditional close-range model and revised default
projection, see [CONDITIONAL_CLOSE_FORECAST.md](CONDITIONAL_CLOSE_FORECAST.md).
The interval coverage and colour models below retain their existing scope.

The forecast interface now supports all **101 clock/calendar chart intervals**:
1–59 minutes, 1–23 hours, 1–6 days, weekly, and 1–12 calendar months.
Support means an interval can be requested, checked and forecast when the model
has sufficient valid history. It does not mean every interval currently has
enough venue history or proven predictive accuracy.

## What is live

The original six native forecasts remain in place. An additional, separately
versioned empirical model (`analog-interval-v1`) handles the other 95 intervals
on demand. Existing trained PAXG 5m/15m research bundles and the completed-minute
5m model retain their existing scope and priority. No historical candidate from
this release replaces those trained models or the registered flow challenger.

Each derived interval is assembled from complete native candles using the same
UTC boundaries as its chart. Calendar forecasts use actual Monday week starts,
month lengths, leap years and the chart's multi-month grouping. Point and
scenario timestamps both use those calendar periods. Missing source intervals,
unfinished periods and inputs received after issue time are excluded.

The model needs at least 165 complete bars to obtain 24 separated six-bar
examples with contiguous context. Gaps can require more. Where history is too
short or stale, the panel shows available/required bars and a readiness message;
it does not create an arrow or an artificial candle. Weekly, multi-day and
monthly PAXG intervals are especially limited by contract history. Calendar
month forecasts use completed-candle scenarios; the constant-duration live
bridge is intentionally unavailable for those intervals.

Seconds and trade-count bars are outside this clock/calendar model. They need
a sufficiently complete ordered trade tape and separate target/timing studies;
ordinary OHLC cannot supply the missing observations.

## Cross-timeframe interaction

The Quant panel has a **Timeframe context** table. Its twelve comparison rows
show each frame's own next unopened candle, selected source, probability lean,
and target opening/closing timestamps. A row opens that frame on the main
chart. The **All 101 chart intervals** chooser prepares any other frame, adds it
to the comparison and opens its chart. Forecasts refresh automatically; normal
updates preserve the table's scroll position and expanded chooser.

The green/red counts summarize displayed rows. They are not a weighted model,
independent confirmations, an overall market probability, or a trading signal.
A red next 5m candle and a green next 4h candle can both occur. The fixed source
priority and all reliability/execution gates are retained. Replay, pinned
history, stale inputs and market switches still hide inappropriate live values.

## Workload and storage

Derived work runs in the background after native forecast work. The worker
processes at most two requested intervals per pass; expensive reads and
calculations leave the event loop. Requests expire after three minutes without
interest. There are at most 24 requested keys and 32 derived forecast cache
entries. Reads are indexed against the existing compact candle caches, limited
to 60,000 rows per source cache and 60,000 combined rows for processing.
The raw/event archive is not scanned for each request.

No raw-data duplicate or new dependency is required. A bounded BTC backfill
added 9,600 hourly, 2,400 four-hour and 1,027 daily candles to the existing compact
cache. Daily venue history begins on 29 December 2023; earlier requested dates
were unavailable and were not filled. Source checks found no missing hourly or
four-hour slots in the requested 400-day range. These inputs support additional
BTC 20h/23h and 2–5 day scenarios. Weekly/monthly history is still short; the 6d
sample also lacks enough separated examples despite having 170 complete bars.
The original PAXG source hashes and the frozen model-study inputs remain intact.

A separate recent cache contains 14 days of authoritative native 1m, 5m and 15m
candles for each market: 20,160 + 4,032 + 1,344 bars per market, **51,072 total**,
with no missing slots in those requested windows. This bridges the gap between
the frozen study inputs and the live engine's 600-candle memory. It does not
extend or rewrite those frozen research sources.

The read-only coverage audit using current recorded native candles plus those
caches found **83/101 PAXG** and **87/101 BTC** intervals ready for empirical
scenarios. These counts describe input readiness at that cutoff, not predictive
accuracy or permanent availability. Unsupported long-history intervals retain
explicit readiness results. Full rows are saved in
`artifacts/all-timeframe-v48-history-coverage.json`.
Immutable issued forecasts and later outcomes use the existing journal. Startup
warms the default comparison set; other intervals are prepared on demand.
Newly downloaded cache pages wake the background reader without requiring a new
native candle. A revision cannot overwrite an issued forecast; if the frozen
input hash differs, its live-bridge context is withheld rather than rebuilt from
different inputs.

While the app runs, a separate background task persists changed, received native
candles into the recent cache every 30 seconds. On startup it detects gaps too
large for the live 600-candle projection and requests at most the most recent
14 days, using public API pages at least two seconds apart. Metadata/network
delays retry without stopping capture. Persisted price inputs must be complete
and available by the cache-write cutoff.

Only the dedicated recent cache is pruned: minute-family bars retain 45 days;
hour/4h bars retain 400 days; daily bars remain for calendar history. Its SQLite
writer sets a 96 MiB page limit and a 4 MiB retained-journal limit. Pruned pages
are reused. This does not prune the application archive, client data, original
bulk cache or frozen model studies. A failed cache write pauses this auxiliary
cache and leaves primary capture running.

## Higher-timeframe model experiment

A fixed offline comparison used the existing **350,548 Delta PAXG minute bars**.
Each interval was reconstructed without filling gaps. It compared:

* An 11-feature price/activity control, using only completed local bars.
* The same regularized logistic estimator with 15 additional inputs from three
  larger canonical timeframes, including explicit unavailable-context masks.
* A training-frequency comparator.

The target is the **next unopened interval's own close minus open**, with a
0.01 flat band. The immediately forming interval is not supplied as an input.
Higher-frame features use only bars ending by the decision cutoff. Training
ends before August 2026, calibration precedes September, and testing covers
September through 21 October 08:00 UTC. Label ends are purged at partition
boundaries. Per-partition sample caps are fixed and selected without labels.

All 101 frames were inventoried. **63** had sufficient chronological partitions
for fitting/scoring; **38** did not. A few representative results follow:

| Target interval | Sampled test targets | Higher-context accuracy | Price-control accuracy | Higher-context calls at >=60% |
| --- | ---: | ---: | ---: | ---: |
| 1m | 4,000 | 48.10% | 43.63% | 1 |
| 3m | 4,000 | 42.48% | 43.13% | 1 |
| 5m | 4,000 | 45.35% | 45.28% | 0 |
| 15m | 4,000 | 48.08% | 49.05% | 10 |
| 30m | 2,332 | 51.42% | 51.24% | 4 |
| 1h | 1,131 | 50.84% | 51.64% | 2 |
| 2h | 530 | 50.38% | 46.42% | 8 |
| 4h | 230 | 53.91% | 52.17% | 0 |

These are separate targets/cohorts. Do not average them into one accuracy or
cherry-pick an interval as a validated winner. **None passed the predeclared
reliability gates**, including selected-call coverage, calibration, adjusted
accuracy bounds and paired comparisons. The 4h result has only 230 test targets;
its percentage is not a reliable directional-performance claim. No weights
were exported, no model was published, and no live execution was enabled.

The final data are revised historical candles, not a verified receipt-time
replay, and related dates/outcomes had already been inspected in earlier work.
This is exploratory evidence. More timeframe inputs did not by themselves
establish an advantage. Family-adjusted seven-day bootstrap intervals are
finite-sample approximations, not live guarantees.

The accepted source-bound study is **7451af3b8bc6e2775a24**, at
`data/forecast-research/interval-context-7451af3b8bc6e2775a24/`.
The original study `94b65c1465a4a3eba667` is preserved with `superseded.json`:
Windows treated minute/month filenames such as `1m.json` and `1M.json` as the
same file. The corrected registration uses unit-qualified filenames and resumed
frame identity checks. Features, estimators, dates and criteria were unchanged.
Only the corrected inventory/report is used. Its artifacts occupy 8,748,029
bytes (8.34 MiB); the preserved first attempt also occupies disk space.

## Verification

* 15 new Python tests cover all 101 interval boundaries, calendar horizons,
  missing/future inputs, cache reads, causal context features, immutable issues,
  API queueing, cache retention/idempotency, restart gap detection, background
  task cancellation/directory isolation and isolation of test labels from calibration.
* 32 existing forecast, live-update, model-contract, export and recovery tests
  passed.
* 14 Node checks cover source/evidence selection, all interval boundaries,
  independent target horizons, stale/replay masking, catalogue interaction and
  UI rendering. The added scroll-preservation assertion passed separately.
* The separate study audit passed **839 checks**, including unique frame
  identities, source/manifest hashes, recomputed labels, purged boundaries,
  probability/metric reproduction and the unchanged registered flow sources.

The UI was inspected with synthetic red/green probabilities and explicit weekly
and monthly history shortfalls. That visual fixture is not live evidence.
Deployment is supervised, uses the existing domain/tunnel and login controls,
and does not acquire or displace a client session.

The first supervised load verified live PAXG 3m, 30m, 2h and 12h issued records.
The final reload includes cache-refresh/frozen-input checks, the BTC backfill
and the rolling-cache background task.
Existing pages need a refresh to load asset version 48.1. See the saved
deployment check for the final login/capture status; point-in-time checks do not
establish uninterrupted availability or forecast accuracy.

Final verification is saved in `artifacts/all-timeframe-v48-completed-deployment.json`:
both login pages returned HTTP 200, the event journal advanced, the fresh flow
recorder reported collecting without an error, and derived PAXG/BTC forecasts
were present with execution disabled. Recent one-minute cache rows for both
markets advanced beyond this process's startup, and the dedicated cache occupied
5,636,096 bytes at that check. Native hour/day inputs were also persisted.
The original minute and flow manifests retained their pre-release hashes.
The temporary UI preview was closed/stopped.
