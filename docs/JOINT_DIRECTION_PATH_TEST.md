# Joint direction and path test — 22 October 2026

**The requested reliable next-candle direction and reliable path have not been
achieved.** This completed candidate failed both qualification screens and was
not deployed. The client model, price-range upgrade and existing trials remain
unchanged.

## What was actually tested

Study `e6419ea8f7adf8cea14d` freezes a single joint model. Four completed minutes
of the forming 5m candle and the preceding 240 minutes supply the existing 65
causal price/total-volume features. The target vector contains the next candle's
own open and six subsequent minute closes: the remainder of the current candle
and all five closes of the next candle. Sampled next-close minus sampled own-open
determines red/flat/green, retaining the 0.01 neutral band.

A shallow pooled median regressor uses explicit horizon and open/close-type
inputs. Its joint distribution reuses intact seven-dimensional residual vectors
from 96 earlier nearest-context donors. It does not independently draw each
endpoint or invent OHLC wicks. A single sampled distribution therefore supplies
both the colour probabilities and close trajectories.

The path band is calibrated on the maximum normalized exceedance across all six
closes. **Joint coverage** requires every one of those closes to be inside its
corresponding band. It is different from the average fraction of individual
closes covered. Neither measurement describes all ticks, intraminute extremes or
the order in which a target and stop were touched.

This distinction is also addressed by work on
[multistep time-series prediction regions](https://proceedings.mlr.press/v179/schlembach22a.html).
The implemented historical calibration does not confer an assumption-free
guarantee for changing live markets.

## Locked chronology and comparisons

The fitting period ends before 1 September 2026. The donor library uses the
first half of September; separate calibration uses its second half. Testing
covers 1 October through 21 October 08:00 UTC. Target ends are purged across every
boundary. The periods have 18,446 / 1,343 / 1,518 / 1,892 eligible parent times.
Fitting is capped at 42,000 pooled output rows. The final period spans 21 UTC
dates. Target grids are disjoint under the existing day-rotated 15-minute sampling.

The same dates and related outcomes had been inspected by prior project studies.
These are exploratory final-revision historical results, not untouched history
or historical receipt-time verification. No future/later test period was added
to fitting, donor selection or calibration. The one CPU thread and reduced
process priority keep the experiment separate from live capture.

The colour comparator is the existing frozen minute model on the same prefixes,
plus an earlier training-frequency baseline. A fixed temperature grid is chosen
on calibration only. Direction requires the established confidence, calibration,
coverage, selected-count and adjusted uncertainty checks. The joint-path baseline
uses the same mark, volatility and donor contexts without the learned median
adjustment. Both path candidates calibrate a whole-grid band independently on
the same earlier calibration period. Joint energy score penalizes the sampled
trajectory distribution; band score penalizes width and misses. Seven-day paired
blocks and the declared family allowance assess improvements.

## Results: failed

| Same 1,892 next-candle targets | Red/flat/green accuracy |
| --- | ---: |
| New joint candidate | **43.55%** |
| Existing frozen minute model | **45.88%** |
| Earlier class-frequency baseline | **44.87%** |

There were 849 red, 821 green and 222 flat outcomes. The candidate made **zero
calls at the fixed 60% confidence threshold**. It failed directional qualification
and underperformed the frozen model. No threshold was lowered to force calls.

| Entire six-close trajectory | Candidate | Matched baseline |
| --- | ---: | ---: |
| Whole-grid coverage, nominal 80% | 78.22% | 78.12% |
| Average marginal coverage | 91.60% | 91.59% |
| Mean band width, price units | 6.183 | 6.179 |
| Joint energy score, lower is better | 2.358862 | 2.358888 |
| Band score, lower is better | 6.859824 | 6.856459 |

The energy-score improvement interval crossed zero. The band-score difference
favoured the baseline. The small coverage increase does not establish useful
path improvement. A broad region containing many outcomes is not evidence that
price will follow a drawn line. The candidate failed the path gate as well.

Four new causal/target/whole-grid tests and **164 independent artifact audit
checks** passed. The audit reproduces labels, sampled trajectories, numerical
model inference, band/energy scores and colour probabilities, and checks all
protected model manifests. The frozen `donors.npz` field named `residuals` stores
normalized source paths; the audit explicitly subtracts exported-model donor
predictions to reconstruct residuals. The original artifacts and failed result
were preserved rather than renamed or rewritten. Artifacts total 13,118,107 bytes.

## Fresh evidence and the next useful input

The existing frozen later-data checker downloaded 714 public minute candles,
including its four-hour context, without retraining. Its next-colour evaluation
has 89 target outcomes from one UTC date and remains `collecting_later_candles`.
Its fixed 22 October–5 November window and minimums remain unchanged. This is not
a passed confirmation or a promise of qualification on its closing date.

The richer published-flow input audit currently has **66 usable four-minute
checkpoints across two UTC dates**, with one qualifying date. The already-frozen
development-readiness protocol requires 2,000 usable checkpoints across 14 dates,
each contributing at least 50. These are input-readiness guards, not an accuracy
certificate; separate development, calibration and independent confirmation must
still follow. Offline periods, stream breaks and rejected timing remain missing.
There is no reconstruction of historical order flow from OHLC.

The optional bounded recorder remains collecting while the app is online. A
historical-data shortcut would need verified **Delta India PAXGUSD** depth/trade
coverage, valid timing, reconciliation, rights and costs before any integration.
[Tardis's Delta documentation](https://docs.tardis.dev/historical-data-details/delta)
describes capture from the global `socket.delta.exchange` feed, so compatibility
with this India contract is not established by the exchange name alone. A public
metadata request exceeded the four-MiB bounded read; no bulk data, API key, account
or paid access was used. No compatible archive has been verified in this check.

More fitting on the same repeatedly inspected OHLC does not turn these failed
results into proof. The next justified experiment is the already-fixed richer
flow hypothesis once its input readiness is met, or a separately verified
historical archive. Neither is guaranteed to produce an edge.

## Saved evidence

- `data/forecast-research/joint-path-e6419ea8f7adf8cea14d/plan.json`
- The same directory's `report.json`, `predictions.npz`, `donors.npz` and `numeric-model.json.gz`
- `artifacts/joint-path-e6419ea8f7adf8cea14d-audit.json`
- `artifacts/regime-b4880730b4380ae6b546-later-20261022T075447388398Z.json`
- `artifacts/published-flow-readiness-20261022-joint-path.json`
- `artifacts/delta-historical-depth-provider-metadata-20261022.json`

No live order execution was enabled. The app was not restarted for this research.
