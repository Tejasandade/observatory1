# Historical next-candle test — 21 October 2026

**Completed. Reliable directional calls were not established.**

The isolated run trained and scored 13 rolling windows in 44.2 seconds,
excluding source loading and feature construction. It used 350,548 saved PAXGUSD minute
candles from 19 February through 21 October 2026. Tests covered 1 May through
21 October 08:00 UTC: **49,415 next-candle targets across 174 UTC dates**.
No VPS or continuous laptop uptime was required for this historical run.

| Earlier-data policy / comparator | Colour accuracy | Probability error (Brier; lower is better) |
| --- | ---: | ---: |
| Earlier training colour frequencies | 46.47% | 0.5754 |
| Frequencies conditional on the developing candle colour | 46.23% | 0.5710 |
| Logistic regression | 46.96% | 0.5595 |
| Shallow boosted trees | 47.09% | 0.5579 |
| Policy selected using preceding validation | 47.27% | 0.5576 |

The preceding validation selected the fixed tree/linear ensemble in all 13 windows.
Its probability error was 3.1% lower than the training-frequency baseline.
That probability improvement does not establish high-confidence next-candle calls.

At the predeclared **60% confidence threshold**, the selected policy made only
**37 calls; 16 were correct (43.2%)**. Call coverage was
0.075% and selected-call calibration error was 0.195.
The adjusted accuracy lower bound was 24.3%,
well below the registered historical research criterion of 55%. No reliable
high-confidence directional result was established.

## What was tested

The target was the **next unopened 5-minute candle's close versus its own open**,
with a 0.01 tick neutral band. Inputs stop after minute four of the current
candle, one minute before the target opens. Red, flat and green are three
separate classes. Flat targets were retained; they were not discarded to improve
headline accuracy. This does not measure near-close forming-candle prediction,
exact price paths, trade returns or execution.

Each rolling window used 60 days of earlier training data, with its final
14 days reserved for inner model selection before refitting that earlier training
window. A separate preceding seven days calibrated probabilities. The following
14 days were then scored, with a shorter final window. Labels crossing every
boundary were purged. No random train/test split was used. The test results did
not choose the primary policy. Dependence checks resampled seven-calendar-day
blocks, with adjusted intervals for the predeclared comparisons.

## Interpretation and limits

Historical tests let us compare and reject candidate changes quickly on this
laptop. They do not turn the existing live-forward study into a completed test.
The saved candles are final provider revisions; past receipt-time availability
is reconstructed. Related dates/outcomes were inspected in earlier project
studies, so this is exploratory chronological evidence, not untouched history.
Only total venue volume was used. Missing historical buy/sell or depth inputs
were not invented.

The live price model, forward plan, evidence gates and their records remain
unchanged. This experiment did not publish a replacement model or enable orders.
Future candidates can use this runner, but repeated tuning against these same
test outcomes must be disclosed and needs a separately held-out comparison.

## Reproduction and saved results

Study: `d75f7657453252dc004c`. The registered plan binds source-data hashes, code,
parameters, thresholds and dates. The runner saves each fold's probabilities
and hash; interrupted work resumes from verified completed folds. The completed
report cannot be overwritten. This study occupies 4.58 MiB,
without another copy of the minute database or model weights.

- Plan: `data/forecast-research/historical-next-d75f7657453252dc004c/plan.json`
- Full scores: `data/forecast-research/historical-next-d75f7657453252dc004c/report.json`
- Fold predictions: `fold-01.npz` through `fold-13.npz` in that directory.
- Independent result audit: `artifacts/historical-next-d75f7657453252dc004c-validation.json`
- Environment: `artifacts/historical-next-d75f7657453252dc004c-environment.json`
- Runner: `gold_observatory/historical_direction.py`

Validation: 17 affected tests passed. All 13 saved fold hashes, split boundaries,
disjoint targets, reported overall scores and unchanged live manifests were
independently checked. The live service remained running during the experiment.

Run a registered, unfinished experiment with:

```powershell
.tools/forecast-research/Scripts/python.exe -m gold_observatory.historical_direction --tick 0.01
```

A completed identical experiment is preserved and refuses to overwrite itself.
