# Historical PAXG aggregate-trade study — 21 October 2026

This is one fixed offline experiment. It tests whether sub-minute spot trade
side/size information adds next-candle skill over matched price and activity
inputs. It cannot establish live reliability, supply the client app, export an
executable model, or authorize orders.

## Sources and resource budget

The inputs are six public Binance spot PAXGUSDT aggregate-trade archives for
April–September 2026, the existing checked spot minute archive, and the existing
Delta India PAXGUSD candle caches. The download cap is 128 MiB compressed, each
archive is limited to 32 MiB compressed/256 MiB expanded, and CSV processing
streams one month at a time. Only compact per-origin features are retained
besides the checksummed original ZIPs. Research uses one CPU thread and below
normal process priority, with a pause below 256 MiB available RAM.

Binance's current [dataset terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md)
restrict commercial use. The terms snapshot and hash are retained. This offline
research screen does not grant permission to use the data or derived model in
the client product. No fitted model is exported or integrated into it.

## Exact target and fixed comparison

At the four-minute checkpoint of a Delta five-minute parent candle, predict the
**next unopened five-minute candle's own close minus open**: green above 0.01,
red below -0.01, otherwise flat. This is separate from the forming candle, a
future price path, or trade profitability.

Three fixed estimators use the identical target origins and partitions:

| Model | Inputs |
| --- | --- |
| Price control | Existing 65 multiscale Delta inputs |
| Timing/activity control | Those 65 + the prior 24 lagged spot-minute inputs + 9 new sub-minute spot return/quantity/aggregate-count inputs |
| Candidate | The timing/activity control + 6 side/size inputs |

All use StandardScaler and regularized multinomial logistic regression with
C=0.1, at most 500 solver iterations and seed 23. There is no estimator sweep,
feature-subset search or post-test confidence-threshold choice. A fixed set of
temperatures is selected on the separate earlier calibration period only.
Training class frequency is a fourth comparison.

The new features use 30-, 60- and 180-second event-time windows ending ten seconds
before the checkpoint. They contain observed first-to-last aggregate-print
return, log quantity, log aggregate count, taker-quantity imbalance and aggregate
quantity concentration. The control receives the same source timing and activity
as the candidate. This tests added side/size information rather than attributing
an improvement from fresher spot prices to trade pressure.

An aggregate print can combine executions. Its count is not raw execution count,
and size concentration is not an institution/participant identifier. Buyer-maker
true means sell aggression; false means buy aggression. No Delta buy/sell tape,
queue changes, hidden orders or stops are reconstructed from Binance trades.

## Data quality and timing

ZIP hashes, member names, microsecond timestamps, numeric values, monotonic
aggregate IDs/times and buyer/maker fields are checked. Duplicates are rejected,
not silently removed. Recorded aggregate-ID jumps in the first 230 prefix
seconds make the parent ineligible. Quiet bins are explicit empty intervals in
the final archive; their historical receipt-time availability is not certified.

The first three full prefix minutes are reconciled against existing spot-minute
total quantity, taker-buy quantity and quote quantity. Only those past prefix
minutes determine reconciliation eligibility; the target and later suffix do not.
Relative tolerance is 1e-5; absolute tolerance is 1e-5 in base quantity and .01
in quote quantity. The fourth, unfinished-with-respect-to-the-embargo minute is
not used to filter the sample by its eventual total.

Final published archives may have later revisions. Their original live receipt
times are unknown. The ten-second embargo is an explicit timing assumption,
not proof that every historical feature was delivered in time. Venue/quote
differences also remain: Binance spot USDT is not Delta perpetual USD.

## Chronological evaluation and acceptance

The test window is 1 June through 1 October 2026 UTC, split into nine following
fortnights (the last shorter). Each fold trains on 45 preceding days, calibrates
on the following seven preceding days, then scores its test period. Label ends
are purged at each boundary. Candidate and controls receive identical samples.

The fixed selected-call confidence threshold is 60%. Required historical gates
include 500 selected calls across twenty dates, at least 5% call coverage,
adjusted selected-accuracy lower bounds above 55%, selected calibration error
at most .08, and positive paired Brier/selected-hit gains over all controls.
Seven-day calendar blocks retain intraday dependence; conservative family
allowance and an adjusted binomial bound are used. Finite bootstrap intervals
are approximations under dependence assumptions, not future guarantees.

These Delta dates/outcomes were already examined in earlier project research.
The current test is therefore exploratory historical evidence, even when its
features are computed causally and its fitting partitions are chronological.
Independent later confirmation would still be required. A failed comparison
stops this hypothesis; its test is not repeatedly retuned until it passes.

## Running and artifacts

```powershell
.tools\forecast-research\Scripts\python.exe -m gold_observatory.aggtrade_study --register-only
.tools\forecast-research\Scripts\python.exe -m gold_observatory.aggtrade_study
```

Registration binds source hashes, archive checksums, runtime versions, criteria,
source-candle hashes and the unchanged live manifests before fitting. Monthly
feature caches and completed folds are verified on resume. A completed report
cannot be overwritten. Downloads and fitting never run inside the live backend.

Primary format reference: [Binance public-data specification](https://github.com/binance/binance-public-data).

## Completed result

Study **64958158365c34f80e0b** completed on 21 October 2026. It processed
**5,249,856 aggregate prints** across the six months. All archives matched their
published checksums, aggregate IDs had no gaps, and all prefix-minute quantity,
buy-quantity and quote-quantity reconciliations passed. The joined dataset has
52,342 eligible origins. The nine following test folds contain **34,869 distinct
next-candle targets across 122 UTC dates**, June through September.

| Model | Accuracy, all 34,869 targets | Multiclass Brier, lower is better | Calls at confidence >=60% | Correct / selected | Selected accuracy | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Training class frequency | 46.18% | 0.572784 | 0 | — | — | 0.00% |
| Delta price control | 46.86% | 0.558236 | 138 | 58 / 138 | 42.03% | 0.40% |
| Matched timing/activity control | 46.40% | 0.558658 | 677 | 329 / 677 | 48.60% | 1.94% |
| Candidate with trade side/size | **46.44%** | **0.558575** | **606** | **289 / 606** | **47.69%** | **1.74%** |

All-target accuracy includes green, red and flat, using each model's highest
probability class. The realized test class counts are 15,731 green, 16,271 red
and 2,867 flat. Selected accuracy is a different metric and must not be presented
as all-candle accuracy. Each model's selected set differs; comparisons of their
selected percentages alone are not a paired experiment.

The candidate's 606 selected calls span 109 dates, but their adjusted accuracy
lower bound is **41.14%**, below the fixed 55% requirement. Selected confidence
calibration error is **0.1594**, above the .08 limit, and 1.74% coverage is below
the 5% requirement. A reported confidence above 60% did not translate into a
corresponding observed success rate.

The paired, family-adjusted seven-day bootstrap intervals also fail to show
added skill over the matched controls:

| Candidate gain over comparator | Brier improvement interval | Selected hit-rate improvement interval |
| --- | ---: | ---: |
| Timing/activity control | -0.000521 to +0.000902 | 0.00 to 0.00 percentage points |
| Delta price control | -0.002355 to +0.001855 | -1.55 to +4.76 percentage points |
| Training frequency | +0.006740 to +0.021348 | -5.13 to +8.64 percentage points |

Positive improvement favors the candidate. Hit-rate comparisons use the same
candidate-selected origins for every comparator. The timing control and
candidate make the same directional choice on all 606 such origins; adding
side/size changes confidence and some other predictions, not those chosen
directions. Better Brier loss than training frequency alone is insufficient
because the candidate does not beat the stronger price/activity controls.

**Conclusion: this particular fixed trade-side/size experiment did not establish
reliable next-candle direction.** It does not justify replacing the live model,
removing the no-edge state, claiming a profitable strategy, or drawing a more
certain future price path. No model was exported or published. No live model,
trial source, chart setting, or order-execution setting was changed. No further
model variants were selected from these outcomes.

This negative result is useful: these six trade features do not supply the
missing evidence, despite complete archive coverage. It does not prove that all
order-flow features or all forecasting methods fail. The existing independently
recorded Delta flow study remains separate. It preserves actual receive-time
information; it still needs sufficient eligible observations and later
validation before any reliability claim. Reusing these historical outcomes for
more feature selection cannot create an independent confirmation set.

## Verification and storage

The 12 focused tests passed, including buyer/maker mapping, microsecond units,
malformed-row rejection, prefix reconciliation, purged splits, and tests that
later events/labels cannot alter earlier inputs or fitted calibration. A
separate audit recomputed **every test label directly from the Delta minute
sources** and independently reproduced accuracy, Brier, selected counts,
selected accuracy and coverage for all four models. It also verified source,
archive, feature-cache, dataset, prediction and fold hashes, probability validity,
fold separation and unchanged live manifests/trial sources.

The first audit retained at
`artifacts/aggtrade-64958158365c34f80e0b-validation.json` flagged the saved terms
document's physical-byte hash. Registration hashed downloaded UTF-8 text; Windows
text-mode saving converted its 115 LF endings to CRLF. The exact LF-normalized
text matches the registered hash. The audit was corrected to check that
normalization only and to retain both hashes. No registered experiment source,
data, outcome, or criterion was changed. The corrected audit passed at
`artifacts/aggtrade-64958158365c34f80e0b-validation-v2.json`.

The research adds **126,655,519 bytes (120.79 MiB)** of archive and study artifacts,
including 83,702,738 bytes of compressed original archives. No expanded monthly
CSV is retained. Fitting/scoring took 23.94 seconds after ingestion/feature
preparation; that is not the total download/processing time. Original ZIPs and
compact features remain available for audit. This footprint excludes the
pre-existing minute caches and Python environment.

After the run, local and public `/login` pages both returned HTTP 200. The pilot
reported running, and the independent live flow recorder reported collecting
with no error. This point-in-time check does not establish uninterrupted uptime.

Machine-readable results: `data/forecast-research/aggtrade-64958158365c34f80e0b/report.json`.
Frozen registration: `data/forecast-research/aggtrade-64958158365c34f80e0b/plan.json`.

To repeat the independent artifact verification without training or downloading:

```powershell
.tools\forecast-research\Scripts\python.exe scripts/audit_aggtrade_study.py data/forecast-research/aggtrade-64958158365c34f80e0b --output artifacts/aggtrade-audit-new.json
```

Use a new output filename: the audit preserves earlier reports instead of
overwriting them. An audit pass confirms artifact integrity and score
reproduction, not forecast reliability or commercial data rights.
