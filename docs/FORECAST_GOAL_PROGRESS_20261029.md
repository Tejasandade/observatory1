# Forecast reliability goal — 29 October 2026

**Goal status: active; not achieved.** This turn made research progress: a new coherent model was implemented, an unexposed historical confirmation was completed, and the existing flow trial was audited against the client's literal candle target. The results do not qualify a replacement live forecaster.

## New conditional native-path model

`native_distribution.py` fits a supervised distributional forest to intact earlier native paths. Its weights determine both the second future candle's own-open red/flat/green probabilities and the first six future native closes. This avoids using unrelated distributions for the arrow and the path. The first future candle may have opened by the time the preceding close arrives; the scored colour is explicitly the **second** future candle. A red candle may still close above the issue mark.

Inputs are 96 completed native bars with a 24-bar price/volume sequence and several past-only context scales. There are no inferred aggressor sides, synthetic gap fills or future features. Training uses at most 24,000 origins, 64 fixed ExtraTrees and one CPU thread. Probability calibration and whole-grid band calibration have separate earlier months. Numeric JSON/NPZ exports contain no pickle and can run without sklearn. Portable inference was checked against sklearn leaf routing in tests and against actual artifacts on 32 earlier calibration cases per frame; native path colours and probability mass agree.

The final frozen protocol is `data/forecast-native-distribution/e6f272b89ecb9549ce38/plan.json`. It was registered before downloading any confirmation prices. An indexed inventory found no existing project BTC 5m/15m target rows in the selected January–September 2025 period. An initial registration was superseded **before download** to add timestamp-grid availability denominators; model parameters were unchanged and the original registration is retained.

The download supplied 175,665 native 5m candles and 58,747 native 15m candles, occupying about 57 MB including CSV exports. Fit: January–October 2024; probability calibration: November 2024; band calibration: December 2024; confirmation: 1 January–15 September 2025. Forecasts were scored at every sixth native origin to keep the six-close target grids separate. Complete target paths were purged at partition boundaries. Both confirmation sets had 100% input coverage and no unknown outcomes. Historical receipt delay is unverified, so even a successful historical result would remain distinct from a live-issued certificate.

## Full confirmation results

| Native frame | Cases / days | Model accuracy | Frequency control | Previous-colour control | Model Brier / previous-colour Brier |
| --- | ---: | ---: | ---: | ---: | ---: |
| BTC 5m | 12,335 / 257 | 49.70% | 49.49% | 50.34% | 0.50500 / 0.50907 |
| BTC 15m | 4,111 / 257 | 48.55% | 48.29% | 49.82% | 0.50358 / 0.50512 |

Lower Brier error is better. BTC 5m probability error improved against both controls with positive family-adjusted seven-day-block intervals, but directional accuracy did not reliably improve. Neither model produced a call at the frozen 60% confidence threshold. There were no threshold changes to manufacture calls.

Six-close simultaneous band coverage was 79.09% at 5m and 80.83% at 15m. The 15m interval score improved against both controls, but its joint-path energy score did not reliably beat the frequency control. The 5m interval score was worse than the previous-colour control. Consequently, **neither complete direction-and-path gate passed**. These BTC results are not directly comparable to the older PAXG 45.76% number: the asset, period and cohort differ.

The protocol adjusts uncertainty across two registered frames and thirteen checks, requires useful call coverage, checks missing-input/unknown-outcome coverage, and requires improvements against both controls. Every failure remains in the report. No model pointer, existing prospective plan or live order authority was changed.

Artifacts: the candidate directory contains the frozen plan, download provenance, package/source versions, per-frame reports, numeric models, all confirmation predictions and `numeric-audit.json`. The scoring command refuses altered frozen code or active pointers. It can resume completed frame reports without choosing a different model from their results.

## Native-target audit of the existing order-flow trial

The original flow trial uses a one-tick neutral band and reconstructed minute opens. A separate read-only audit compared its already-issued forecasts to the first timely nonhistorical native 5m candle close, with a zero-width literal body target. The registered trial and its November completion date were left unchanged.

On 685 matched PAXG targets, the flow candidate hit 48.61%, its price-only control 48.18%, and the existing frozen price model 46.42%. The flow candidate's 196 selected calls hit 56.63%, but its simple 95% Wilson lower bound was only **49.63%**. The price control also hit **56.63% on the exact same selected cases**. Six native labels differed from the registered labels. Ineligible inputs, missing timely native closes and non-forward resolutions were excluded explicitly. This is a target audit, not permission to certify a different target retrospectively.

The existing flow fit used only 329 training origins. Its fitted split counts include real imbalance inputs, but many flow splits concern collector coverage and gaps. The audit does not establish that the current sampled-flow model adds reliable direction beyond price inputs.

Audit: `artifacts/flow-native-audit-20261029-paired.json`. The original initial audit is preserved separately.

## Verification and next action

Six focused tests passed: future-input rejection, native own-open target semantics, intact sampling, probability/path agreement, numeric export parity and corrupt-model rejection, and native-versus-registered flow target audit/forward exclusion. The research job completed while capture continued in app PID 20800 with no service restart. The active forecast manifests still match the hashes taken before registration.

The next model work should use additional native microstructure information and a correctly labelled target, with collector health separated from economic predictors. It should not rerun tuned variants on this now-exposed BTC confirmation or on the already-inspected October PAXG test and call the result independent. More stored OHLC alone did not establish direction. A future/native-flow candidate needs its own frozen evaluation and new evidence; this turn does not claim coverage or reliability for PAXG, other assets, all chart intervals, or exact intrabar price routes.

The user's full forecasting objective remains intact and active. This turn's evidence changes the next action; it is not a completion claim or a narrowed definition of success.
