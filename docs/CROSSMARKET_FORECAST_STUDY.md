# Cross-market next-candle attempt — 21 October 2026

**This attempt did not establish reliable next-candle accuracy.** Neither the new
spot/flow classifier nor Chronos-2-small earned replacement of the live model.
All outcomes, failed criteria and the unavailable confirmation attempt are retained.

## What was tested

The target remains the next unopened Delta India PAXGUSD 5m candle's close versus
its own open, with the existing 0.01 neutral band. Forecast inputs stop after
minute four of the current candle. The current forming candle is a different task.

The classic challenger adds 24 cross-market features to the existing 65 price and
volume inputs: lagged PAXG spot returns, ranges, relative activity, Binance taker
imbalance, price-ratio changes and return relationships. Binance inputs have a
fixed one-minute lag. Its taker volume is not relabelled as Delta volume.

Delta is quoted in USD and Binance in USDT. Their price ratio includes the quote
currency difference and is not a pure executable arbitrage premium. Missing
minutes are rejected; they are not interpolated into an apparently complete feed.

The [Binance public-data specification](https://github.com/binance/binance-public-data)
defines the kline columns, microsecond timestamps and archive checksums. The
separate cache contains 377,280 verified spot minutes in 28 archives, about 27 MiB
including compressed arrays and the original archives. It does not modify chart
history, captured Delta flow, client levels or recordings.

The [Apache-licensed Chronos-2-small](https://huggingface.co/autogluon/chronos-2-small)
checkpoint has 28M parameters. It ran in a separate CPU research environment at
revision `ddec01313e50b6bc58ebaa92ede81bc24a3d9f9a`, with local safetensors and
fixed dependency/source hashes. The full 120M model was not run.

For Chronos, the numerical target is candle-body change, close minus own open.
The current full-body target is masked unknown while available prefix covariates
remain in their native time slot. One next slot is forecast directly. Sorted
quantiles are converted to approximate class probabilities and calibrated on an
earlier week. There are separate price-prefix and spot/flow variants. Different
forecast origins cannot exchange information through joint batching.

## Full chronological classifier test

The evaluation covers 49,319 disjoint targets across 173 UTC dates, from 1 May
05:30 IST through 21 October 05:30 IST. It uses 13 rolling folds: 60 earlier training
days, inner selection on their final 14 days, a separate seven-day calibration
period, and the following fortnight for testing. Target ends are purged at every
boundary. Both feature sets choose among the same linear, shallow-tree and equal
ensemble candidates using earlier validation only.

| Policy on the same 49,319 target candles | Red/flat/green accuracy | Brier, lower is better | Calls at ≥60% confidence | Correct selected |
| --- | ---: | ---: | ---: | ---: |
| Training frequency | 46.48% | 0.57540 | 0 | — |
| Price-only research control | 47.26% | 0.55760 | 37 | 16/37, 43.24% |
| Price + lagged spot/flow | 46.83% | 0.55799 | 564 | 302/564, 53.55% |

The new inputs produced more confident calls but did not improve all-target
accuracy or Brier score over the price control. Selected calls covered only 1.14%
of targets. Their adjusted lower accuracy bound was **44.28%**, and selected-call
calibration error was 0.0843. That does not establish the required advantage.

The fixed criteria require at least 500 selected calls across 20 dates, at least
5% useful call coverage, both adjusted accuracy bounds above 55%, selected-call
calibration error no greater than 0.08, and positive paired improvements over the
controls. Seven-day blocks and a conservative family allowance account for the
multiple comparisons. Criteria were not loosened after seeing the results.

## Actual Chronos-2 comparison

Foundation inference uses fixed hourly origins, with seven earlier calibration
dates and test boundaries 1 September 05:30 IST to 21 October 05:30 IST. There are
163 valid calibration origins and 1,178 test targets over 50 UTC dates. These
numbers must not be directly compared with the larger classifier cohort above.

| Policy on the same 1,178 target candles | Accuracy | Brier |
| --- | ---: | ---: |
| Price-only research control | 47.88% | 0.55879 |
| Classic spot/flow challenger | 47.88% | 0.55912 |
| Chronos-2-small, price-prefix inputs | 46.43% | 0.57511 |
| Chronos-2-small, spot/flow covariates | 43.97% | 0.57578 |

Both Chronos variants selected temperature 3.0 on the earlier calibration week.
Each made only one ≥60% call, which was wrong. Neither demonstrated reliable
direction or an advantage over the matched classic models. A larger model or
more confident display cannot be credited with an improvement that did not occur.

## Independent older confirmation was unavailable

A separate test was locked before requesting previously uncached Delta targets
for January to mid-February 2026. The exchange returned empty pages. Its
[official product record](https://api.india.delta.exchange/v2/products/PAXGUSD)
reports launch at **19 February 2026, 18:49:30 IST**, after the entire reserved
period. The download was stopped and the period was recorded as unavailable.
No model was trained or scored on it, and it is not a passed confirmation.

The original precommit and runner are retained. The operational runner now
rejects this known impossible period without starting a download. That later
availability guard is not a change to a scored model or test outcome.

The development dates above were already inspected in earlier project work, so
they remain exploratory historical evaluation. Current evidence fails even those
historical criteria. Independent later outcomes are still required for a stronger
claim; they may also fail. Downloading later candles when the laptop is available
does not require continuous laptop uptime. The existing frozen regime checker
evaluates its own earlier candidate, not these new cross-market models.

## Artifacts and validation

- Main study: `data/forecast-research/crossmarket-b3bec749477ca7221310/`.
- Frozen `plan.json`, 13 fold NPZ/JSON pairs and `all-predictions.npz`.
- `report.json`, `foundation-inputs.npz`, `foundation-output.npz` and
  `foundation-report.json` in the same directory.
- Individual Chronos forecasts and raw quantiles are retained in the two
  `foundation-*.jsonl` files; diagnostics retain crossing rates and hashes.
- Final audit: `artifacts/crossmarket-b3bec749477ca7221310-validation-final.json`.
- Batch isolation: `artifacts/crossmarket-b3bec749477ca7221310-batch-isolation.json`.
- Unavailable test: `data/forecast-research/blind-next-6f42db416dd3b90d4ff6/`.

Thirty-nine affected checks passed, including future-input exclusion, time-slot
alignment, separate calibration, volume units and insufficient-coverage rejection.
The saved scores, hashes, purged boundaries and nonoverlapping targets were
independently checked. Source and package versions are pinned. A preflight-only
plan was superseded to correct the family allowance before any fitting/scoring;
it remains saved. No completed result or existing live trial was reset.

Live minute/flow manifests remain unchanged. No new forecast model, directional
certificate or order execution was enabled. These tests measure candle colour;
they do not establish an exact future price path, fills or profitability.
