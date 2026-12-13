# Forecast improvement test — 23 October 2026

**A stronger candidate was implemented and tested. Reliable next-candle direction
and a reliable central price path were not achieved.** The candidate remains
offline. The app's four model manifests were preserved; no research candidate
was promoted.

## What changed in the model

Study `7df55a3c7123506b1342` tests information the existing summary model can lose:
the order of the latest 24 completed one-minute observations. Each minute supplies
return, body, range, close location, relative total volume and a missing-volume
flag. These 144 inputs join the existing 65 causal context features. There is no
invented historical aggressor-volume split.

A regularized XGBoost classifier predicts the next **unopened** five-minute
candle's own close relative to its own open. An identically configured classifier
without the new sequence inputs isolates whether those inputs help. The frozen
live model and a training-frequency baseline are additional controls.

A separate quantile model predicts six subsequent minute closes. Its uncertainty
band is calibrated against the worst miss across the entire sequence. That is
stricter than counting how often individual endpoints lie within a band. It does
not reconstruct ticks, intraminute extremes, or which of a stop and target is hit
first. These path quantiles and the classifier are separate outputs, not samples
from one joint colour/path distribution.

The implementation uses the documented [XGBoost classification and quantile
objectives](https://xgboost.readthedocs.io/en/stable/parameter.html). Model size,
hyperparameters, dates, comparators and gates were recorded before fitting; no
search was performed on the reported test results.

## Chronology and results

- Fit: 18,382 eligible origins before 1 September.
- Probability calibration / baseline shape: 1,338 origins, 1–15 September.
- Whole-grid band calibration: 1,513 origins, 15 September–1 October.
- Test: **1,886 origins across 21 UTC dates**, 1–21 October, ending before 08:00 UTC.
- Targets crossing split boundaries are purged. Six-minute target grids do not
  overlap. Both the input context and target candles must be contiguous.

These final-revision historical dates were already examined by earlier studies.
They are an **exploratory comparison**, not untouched confirmation or a replay
of historical receipt timing. The reserved 22 October–5 November study was not
read, fitted or altered.

| Same next-candle targets | Correct | Accuracy |
| --- | ---: | ---: |
| Existing live model | 864 / 1,886 | 45.81% |
| Same new classifier, aggregate inputs only | 836 / 1,886 | 44.33% |
| New sequence classifier | 865 / 1,886 | **45.86%** |
| Earlier training-frequency baseline | 846 / 1,886 | 44.86% |

All red, flat and green outcomes remain in the denominator. The new model makes
**zero directional calls at the fixed 60% selection threshold**. Its probability
loss improves over the matched aggregate-only control, with a positive adjusted
block interval, and is slightly lower than the old live model's loss. But the
new classifier gets only **one more next candle correct** than the existing live
model on these targets. Better probability loss is not a claim
of reliable red/green calls. No threshold was reduced to manufacture a pass.

| Six-close uncertainty region | Earlier-residual baseline | New sequence model |
| --- | ---: | ---: |
| Entire sequence covered, nominal 80% | 76.56% | **77.73%** |
| Average band width, price units | 6.562 | **5.523** |
| Band score, lower is better | 7.256 | **6.268** |
| Central-line mean absolute error | **1.1411** | 1.1445 |

The new bands are **15.8% narrower** and their score improves by **13.6%**.
The paired, seven-day block interval for band-score improvement is positive
`[0.8187, 1.1591]`. The corresponding central-line error improvement interval
`[-0.00658, -0.00025]` favours the baseline: the central line is slightly worse.
Consequently the predeclared full path gate
also fails. The range improvement is worth retaining for future confirmation;
it does not justify labelling the projected line reliable or deploying a failed
directional model.

![Aggregate test comparison](D:/xau_c/artifacts/sequence-forecast-corrected-20261023.png)

## Verification and operational impact

Eight focused tests passed, checking future-input isolation, next-own-open labels, missing
minutes, explicit missing volume, split purging, whole-grid coverage, midnight
window separation and the bounded cache reader. A
separate artifact audit reloads saved models, rebuilds test features and labels
from the original candle caches, recomputes probabilities and path metrics, and
checks source/model hashes. All 65 audit checks passed. The audit result is in
`artifacts/sequence-7df55a3c7123506b1342-audit.json`.

The first completed run, `sequence-d364a173781565bd7e9a`, failed its audit because
five pairs of test origins were only five minutes apart at UTC day transitions.
The next-candle bodies were disjoint but the six-close grids overlapped by one
minute. Its raw results and an explicit audit-finding file are preserved. The
corrected run excludes origins less than ten minutes after the last retained
origin using timestamps only: 80 exclusions across all periods, six in testing.
All model hyperparameters, calibration dates and acceptance gates remain the same.
The original figures reported during progress are superseded by the table above.

The study uses one CPU thread, reduced process priority and memory guards. It
does not run inside chart requests. No app restart was needed for the research;
no trading activation or model promotion was performed. The final research artifacts total about 4.5 MB,
including models and saved predictions. The earlier run is retained separately;
there was no new large market-data download.

The final service check at 04:50 UTC on 23 October found both the old app and
supervisor absent, despite a stale status file saying running. Windows reported
a boot at 10:13:10 IST that morning. The existing launcher was started at
04:53:34 UTC to restore the service after that reboot; the Cloudflared Windows
service was already running. This recovery does not deploy the research model.
The failed health snapshot is retained in
`artifacts/sequence-20261023-service-verification.json`; its saved capture/flow
fields were stale and must not be interpreted as evidence of live collection.

Recovery was verified at 04:57:47 UTC (10:27:47 IST): local login HTTP 200,
unauthenticated quant API HTTP 401, both processes alive, no supervisor retries,
and the public client URL displaying the expected sign-in form in the browser.
Published-flow capture had a new session with six saved records and 60 observed
messages; the latest save was under six seconds old. The verified snapshot is
`artifacts/sequence-20261023-service-restored.json`.

The initial TimesFM preflight found only about 600 MB available on this 8 GB
laptop. [Google's TimesFM 2.5 checkpoint](https://huggingface.co/google/timesfm-2.5-200m-pytorch)
is an Apache-licensed 200M-parameter model. Its real inference was **not run**;
loading it under this memory pressure would compete with the live app. Its
existence is not evidence of a market forecasting advantage.

## What the evidence supports next

The richer published-book/trade-flow collector was active during the study. The input
audit finds **187 usable checkpoints across two qualifying UTC dates**, versus
the already registered development minimum of 2,000 across 14 dates. That is
data readiness, not predictive qualification. Missing offline periods cannot
be reconstructed from candles.

The next substantive information test remains that fixed flow hypothesis, or
a verified historical archive for the exact Delta India PAXGUSD contract. More
compute permits testing larger candidates, but cannot supply missing market
information or establish accuracy by itself. Any successful development result
still needs a frozen evaluation on separate dates. Repeatedly tuning the already
inspected October period would not provide that proof.

## Reproduction

```powershell
.tools/forecast-research/Scripts/python.exe -m gold_observatory.separated_sequence_study --register-only
.tools/forecast-research/Scripts/python.exe scripts/audit_sequence_forecast.py data/forecast-research/sequence-7df55a3c7123506b1342 --output artifacts/sequence-audit-NEW.json
```

The runner refuses to overwrite fitted or completed experiments. The earlier
registration `sequence-1ff5da43a00d8d69a983` contains no fitted model or result;
pre-run checks led to clearer empty-input handling and a training memory guard.
It is retained for provenance, not counted as another model experiment. A
pre-fit corrected registration `sequence-9b5ce3ec703aec2a5d09` stopped at its
memory guard and has no fitted artifacts. The final runner uses a bounded
reader that preserves the original candle hashes while avoiding full-cache
sorting/copy buffers. Once the user freed memory, the corrected run completed.
