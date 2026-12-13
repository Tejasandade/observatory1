# PAXG minute-model upgrade — 21 October 2026

The active experimental PAXGUSD 5m colour model is now
`minute-multiscale-v2:43ba74ae32096ffe3537`. This improves probability scoring;
it does **not** establish reliable next-candle direction, a future price path,
or trading profitability. The existing “No clear edge” checks remain intact.

## Model and data

- Four hours of contiguous closed 1m context and 65 causal inputs, replacing
  60 minutes and 24 inputs. These include multiple price/volatility horizons,
  volume participation, developing-candle path, wicks, and distance from the
  candle open relative to estimated remaining volatility.
- The forming-candle head uses shallow histogram gradient-boosted trees.
  The next-candle head uses a fixed 50/50 tree/logistic probability ensemble.
  Those choices were selected by the two earlier chronological validation folds,
  before looking at the final or later comparison results.
- Training source: 334,228 saved PAXG minute candles, February to 9 October.
  Valid four-phase examples: 88,524. Origins follow a rotating 15-minute stride.
  Labels crossing any training/calibration/test boundary are purged; all phases
  of one parent candle stay together. Temperature calibration uses separate,
  preceding data, never the final/later comparison.
- Independent later download: 16,320 minutes from 10 October 00:00 through
  21 October 08:00 UTC, stored separately. No missing requested minutes.
  The same 1,071 parent origins per phase were used for both frozen models.
  This period was not used to fit/calibrate either model. Related 5m outcomes
  had already been inspected in earlier experiments; this is not claimed to be
  an untouched period for the overall project.

These are provider final-revision reconstructions, not proof of historical
receipt-time availability. Volume is total venue contracts, never an invented
aggressor split. No heavy foundation-model checkpoint was installed or tested.

## Later comparison

Three-class colour accuracy (red / flat within one verified 0.01 tick / green).
Brier is probability error; lower is better. The four rows are dependent
checkpoints of the same candles and must not be counted as independent samples.

| Completed minutes of current 5m candle | Forming accuracy old → new | Forming Brier old → new | Next-candle accuracy old → new | Next-candle Brier old → new |
| --- | --- | --- | --- | --- |
| 1 | 56.1% → 57.3% | .529 → .520 | 41.6% → 44.2% | .593 → .582 |
| 2 | 64.6% → 65.5% | .466 → .450 | 43.5% → 43.7% | .593 → .582 |
| 3 | 72.4% → 72.6% | .398 → .383 | 44.7% → 43.7% | .593 → .582 |
| 4 | 79.4% → 81.0% | .317 → .287 | 44.3% → 44.5% | .593 → .582 |

The new model reduced Brier loss at all eight predeclared target/checkpoint
combinations, and also beat the conditional prefix-colour frequency baseline on
that loss. Individual UTC-day-block intervals for the loss differences are
reported in the JSON. They are exploratory comparisons without multiplicity
correction, not a formal claim of universal superiority. Later accuracy-difference
intervals cross zero at every checkpoint. At minute three, next-colour accuracy
was lower. There were no next-candle predictions above the existing 70% confidence
threshold on this later period. Near-close forming accuracy must never be sold
as unopened next-candle accuracy.

The publication decision therefore distinguishes a **research probability
upgrade** from a **directional classification advantage**, which remains false.
Only experimental inference was published. No indicator threshold or evidence
gate was relaxed to force a confident call. The chart range and scenario paths
still come from their separate, existing models; they were not improved by this
colour-model experiment.

## Runtime and recovery

The live process uses numeric JSON trees and coefficients with stdlib inference.
NumPy/scikit-learn remain isolated in `.tools/forecast-research`. Batched training
features and runtime features are checked for parity. Numeric export matches the
native trained estimators. New artifacts are 110,663 bytes compressed / 371,015
bytes expanded, within the existing loader budget.

Models, features, hashes, model versions, context, receipt cutoffs, and target
times are explicit. Versioned artifacts remain immutable. Invalid dimensions,
cyclic/out-of-bounds trees, invalid probabilities, mismatched hashes, stale
inputs, and context gaps pause the estimate. Fresh estimates require 240
contiguous minutes; existing close-model fallbacks remain available while it
warms up. Updates occur after each completed minute, rather than reissuing a
historical forecast on every quote.

At each new checkpoint, the old v1 model is also evaluated on the **same input
prefix**. Its probabilities are frozen beside the new probabilities. When the
forming and next candles close, both are scored separately. Restart
reconstructions remain excluded. Recent paired scores appear in advanced minute
diagnostics; the existing recent-score window is limited to 2,400 outcomes.
This is not a long-term statistical promotion gate.

An isolated replay of downloaded revisions verified issue/resolve and paired
scoring without writing reconstructed results to the live journal. Mean feature
plus inference time over 100 calls was 1.29 ms, maximum 2.41 ms on this machine.
This microbenchmark does not measure network latency or eliminate service outages.

Rollback: restore the saved previous manifest from
`artifacts/advanced-minute-publication-20261021.previous-manifest.json` to
`data/forecast-research/minute-current.json`. The worker reloads the manifest
without removing old forecasts. The v1 numeric artifact remains unchanged.

## Reproduction and evidence

```powershell
.tools/forecast-research/Scripts/python.exe -m gold_observatory.advanced_minute_study --tick 0.01 --register-only
# The registered study is immutable; use a new version for another experiment.
.tools/forecast-research/Scripts/python.exe -m gold_observatory.minute_comparison --challenger data/forecast-research/minute-43ba74ae32096ffe3537/model.json.gz --incumbent data/forecast-research/minute-714467dc68fc4d1c929b/model.json.gz --cache data/forecast-minute-evaluation-20261021/history-cache.sqlite3 --output artifacts/my-minute-comparison.json
```

- Registered plan and original test: `data/forecast-research/minute-43ba74ae32096ffe3537/`.
- Later comparison: `artifacts/advanced-minute-comparison-20261021.json`.
- Publication decision and rollback manifest: `artifacts/advanced-minute-publication-20261021*`.
- Isolated inference check: `artifacts/advanced-minute-runtime-validation-20261021.json`.
- Synthetic UI screenshot: `artifacts/advanced-minute-v43-synthetic.png` (not live market evidence).
- Source backup before edits: `backups/observatory-20261021T084020221425Z`.

The next data upgrade should be a separately audited, sequence/gap-aware trade
and depth feature set, with quality flags and a price-only fallback, followed by
a registered later-data comparison. Target-before-invalidation and horizon
return distributions need their own labels and tests. Neither historical total
volume nor final OHLC can reconstruct hidden stops, missing order flow, or exact
future tick paths. More confidence on the screen is not a substitute for that
data and evidence.

Implementation reference: [scikit-learn histogram gradient boosting](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.HistGradientBoostingClassifier.html).
