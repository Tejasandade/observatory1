# External forecast models: Jev, Kronos and alternatives

Reviewed 21 October 2026. Model reputation, a well-formed probability and attractive
forecast drawings are not measurements of next-candle accuracy on Candlex data.

## Why the current outlook still says no edge

The completed regime experiment scored 49,371 next-unopened 5m PAXG candles over
174 dates. Its selected policy was 47.11% correct across red/flat/green outcomes,
against 46.47% for prior class frequencies and 47.21% for the general ensemble.
The 94 predictions above the fixed 60% confidence boundary were 49/94 correct
(52.13%), with an adjusted accuracy lower bound of 37.21%. Selected-call calibration
also failed. This does not establish reliable direction. Details and the immutable
report are in [REGIME_FORECAST_EXPERIMENT.md](REGIME_FORECAST_EXPERIMENT.md).

A calibrated 50% forecast can be correct half the time and still offer no useful
directional advantage. Calibration and advantage are different measurements.
Forming-candle colour, next-unopened-candle colour, closing-price error, entire
path accuracy and profitability must remain separate targets.

## Jev: useful structured decisions, untested market forecasts

[Jev's introduction](https://typesafe.ai/blog/introducing-system-one-models-and-jev)
describes fast, typed probabilistic decisions over supplied state. Its reported
workflow comparisons use other models' reference probabilities, rather than
realised future PAXG prices. They do not establish next-candle trading accuracy.
Guaranteed output schema does not guarantee a correct market prediction.

The [confidence documentation](https://docs.typesafe.ai/confidence) explains that
confidence is calculated from the returned probability distribution. It is not
an independent certificate of market forecasting performance.

Useful Candlex research roles could include timestamped news/event classification,
extracting semantic features from announcements, and interpreting a client's
natural-language chart requests. These are proposed applications, not results.
[TypeSafe's use-case guide](https://docs.typesafe.ai/concepts/use-case-map)
explicitly describes combining language-derived features with structured data
and testing against ground-truth outcomes. Any news experiment needs the original
publication and availability times, not later descriptions of historical events.

No Jev API call was run, account created, key read, or client state uploaded.
The [quick start](https://docs.typesafe.ai/introduction/quickstart) requires an API
key. A future test would need bounded usage, a fixed question and model version,
the same causal input cutoffs, retained raw responses and outcome-based evaluation.
Changing provider versions would start a separate experiment.

Its [trading assistant cookbook](https://docs.typesafe.ai/cookbooks/function_calling)
routes requests into chart and statistics functions. Its confidence refers to
interpreting those requests, not the chance that a requested trade will profit.

## Candidate comparison

| Candidate | Appropriate role | Current status |
| --- | --- | --- |
| [Kronos-mini](https://huggingface.co/NeoQuasar/Kronos-mini) | Financial OHLCV sampling; direct candle-colour and close-range challenger | MIT; 4.1M parameters. Completed local comparison: this configuration failed. |
| [Chronos-2](https://huggingface.co/amazon/chronos-2) | Numerical multivariate forecasts with past covariates | Apache-2.0; 120M parameters. Reviewed, not run here. General benchmarks do not establish PAXG direction. |
| [Chronos-2-small](https://huggingface.co/autogluon/chronos-2-small) | Direct next-candle body-change forecasting with additional market inputs | Actual subsequent 28M CPU test failed to establish advantage; see the cross-market study below. |
| [Chronos-Bolt tiny](https://huggingface.co/amazon/chronos-bolt-tiny) | Lightweight close-quantile baseline | Apache-2.0; 9M parameters. Reviewed, not run. Marginal close quantiles do not determine own-open candle-colour probabilities. |
| [TimesFM 2.5](https://huggingface.co/google/timesfm-2.5-200m-pytorch) | Numerical price/quantile comparison | Existing optional adapter; no actual checkpoint inference result here. |
| [TimesFM 3](https://huggingface.co/google/timesfm-3.0-pytorch) | Multivariate research candidate | Downloaded weights have a non-commercial license; unsuitable for silently inserting into the client product. |
| [Qlib](https://github.com/microsoft/qlib) | Research workflow, model comparisons and experiment management | Framework, not a pretrained source of reliable PAXG predictions. Reviewed, not installed. |
| [FinRL](https://github.com/AI4Finance-Foundation/FinRL) | Reinforcement-learning experiments in market simulators | Research framework. Simulation policy rewards are not evidence of next-candle accuracy or executable profits. Reviewed, not installed. |

## The actual Kronos screen

The [official implementation](https://github.com/shiyu-coder/Kronos) models financial
candlestick sequences. The paper's price-ranking and volatility benchmarks are
different from our own-open next-colour task; we must measure the latter directly.

Study: `data/forecast-research/kronos-8602a40a23fd86201c47/`.
The source and both checkpoints are pinned and hashed. Source review preceded
execution. Checkpoints use safetensors; there is no downloaded pickle, dynamic
remote-code loader or model inference in the chart/capture service.

Release chronology was checked separately after registration: Hugging Face dates
the pinned [model](https://huggingface.co/NeoQuasar/Kronos-mini/commit/f4e68697d9d5aed55cef5c96aabc3376bcad9f81)
and [tokenizer](https://huggingface.co/NeoQuasar/Kronos-Tokenizer-2k/commit/26966d0035065a0cae0ebad7af8ece35bc1fb51c)
commits to 9 September 2025, before the 2026 candles
in this screen. The runner's generic pretraining-overlap caveat does not reflect
that additional check. This still is not an untouched local research holdout:
Candlex's previous experiments have already inspected these dates and outcomes.

- Seven earlier calibration dates: 25–31 August. Test dates: 1 September through
  21 October 08:00 UTC. All are previously inspected final-revision history.
- Fixed hourly parent origins, without outcome-based selection. Missing context
  or unmatched targets are counted and excluded using a fixed validity rule.
- At phase four, predict the next unopened 5m candle against its own open. Kronos
  receives 64 complete 5m candles ending at the current parent's open. It samples
  the current and next candle; only the second is scored. We do not label a
  partially formed four-minute candle as a complete five-minute input.
- The existing matched controls additionally see those four forming minutes.
  This is an honest comparison of available policies, not an identical-input
  architecture ablation. The input limitations are retained in the report.
- 32 individual sampled paths, full token distributions, fixed seed per origin,
  Jeffreys-smoothed class counts and preceding-week temperature calibration.
  Averaging sampled OHLC before counting colour would be incorrect and is avoided.
- Venue contract volume is supplied. Unavailable turnover is zero, not invented
  notional volume. No aggressor split or historical book is manufactured.
- Actual close versus sampled median and nominal 80% close-range coverage are
  separate measurements. Invalid decoded OHLC is counted without silent repair.
- A single CPU thread, reduced process priority, bounded memory checks and
  append-only resumable predictions protect the running app.
- Seven-day block comparisons and the existing evidence criteria remain in place.
  The screen cannot publish a model, issue live qualification, or enable orders.

Run or resume the exact registered comparison:

```powershell
.tools/forecast-research/Scripts/python.exe -m gold_observatory.kronos_study
```

The command refuses to overwrite a completed report. It needs the pinned local
cache already prepared for this experiment. Added dependencies are isolated
research installs: `einops==0.8.1` and `safetensors==0.6.2`. The existing CPU
PyTorch 2.4.1 runtime is reused. Total new source/checkpoint cache is about 31 MiB.

## Completed results

**This Kronos-mini configuration did not improve next-candle accuracy or the
closing-price projection. It was not deployed.** This does not establish that
every Kronos size or configuration will fail; it rejects the specific screen above.

There were 162 earlier calibration origins and 1,183 matching test targets over
51 UTC dates. The 31 missing/unmatched scheduled origins were excluded by the
fixed validity rules. Hourly sampling does not establish accuracy on every 5m bar.

| Policy, same 1,183 target candles | Red/flat/green accuracy | Three-class Brier, lower is better |
| --- | ---: | ---: |
| Prior frequency baseline | 44.72% | 0.58920 |
| Earlier research general ensemble | 48.52% | 0.55679 |
| Kronos-mini, raw sampled frequencies | 39.90% | 0.65375 |
| Kronos-mini, preceding-week calibration | 39.90% | 0.60252 |

The calibration week selected temperature 2.0 without using test outcomes. It
softened probabilities but did not change their winning classes. Of the 52
calibrated calls at or above 60% confidence, 20 were correct (38.46%). Selected-call
calibration error was 0.255 and the adjusted accuracy lower bound was 17.10%.
All directional evidence checks failed. The general research ensemble made only
two calls at this confidence boundary, one correct; its 48.52% all-target score
must not be described as demonstrated reliable direction either.

The sampled median close's mean absolute error was **$2.745**, against **$1.869**
for using the latest phase-four observed close. The nominal 80% close band
contained the actual close only **57.57%** of the time. Decoded sampled OHLC was
coherent for **93.00%** of candles. Invalid OHLC was counted, not repaired, and
all finite samples remained in the colour/close measurements. These results do
not justify replacing the displayed projections with this model.

![Completed external-model comparison](../artifacts/kronos-8602a40a23fd86201c47-comparison.png)

Artifacts:

- `data/forecast-research/kronos-8602a40a23fd86201c47/plan.json`
- The same directory's `predictions.jsonl` and `report.json`.
- `artifacts/kronos-8602a40a23fd86201c47-validation.json`
- `artifacts/kronos-8602a40a23fd86201c47-environment.json`

Validation independently checked hashes, input/target chronology, calibration
separation and score arithmetic. A fixed test-origin prediction was reproduced
with the same pinned weights and seed. Seventeen affected tests passed. Live
minute/flow model manifests remain unchanged. A temporary low-memory pause
preserved 952 forecasts; the remaining work resumed with the identical plan.
The local and public login pages both responded with HTTP 200 during the study.

## What would justify the next upgrade

The next attempt has now completed: [cross-market inputs and Chronos-2-small results](CROSSMARKET_FORECAST_STUDY.md).
It did not establish reliable direction. The 120M model above remains untested;
the actual new inference result is for the distinct 28M small checkpoint.

Promote only a candidate that improves probability loss and selected-call accuracy
with adequate coverage, calibration and uncertainty bounds on later data. More
confident guesses alone do not qualify. Test novel information as well as model
families: spot/perpetual premium, funding, checked trade flow and accurately timed
macro/news inputs are hypotheses to evaluate, not promised improvements.

The frozen later-candle checker from the regime study can run when the laptop is
available. Downloaded later candles do not require an always-on VPS. Historical
model screening is fast research; live-issued order-flow validation remains a
separate question.
