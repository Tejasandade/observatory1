# Direct economic direction model — 29 October 2026

The active objective remains **proven reliable next-candle own-open red/green direction and a reliable price path across the requested assets and intervals**. It has not been achieved. No live model, execution permission or registered prospective plan was changed.

## Focus and actual implementation

This turn initially drifted into unrelated workspace/parity work. That work was set aside in `artifacts/deferred-workspace-changes-20261029.zip`; previously existing UI source files were restored byte-for-byte from the verified pre-turn source backup. New deferred modules were moved outside the application and test directories. There is no UI rollout from this turn.

`economic_direction_model.py` learns the literal native candle-body class directly with a fixed 64-tree ExtraTrees classifier, rather than learning direction only through a multi-output future-price regression. It uses 56 causal price/activity features, an asset identity, and 61 economic execution/book features. Health diagnostics remain admission checks, not predictors. No class balancing changes the empirical probability mass.

The shared tree partitions learn from BTC and PAXG. Each asset's inferred probabilities and seven-coordinate path distributions use only its own intact earlier path donors. An asset absent from a tree leaf falls back to its own earlier training prior. No BTC path is substituted for PAXG, and the next-candle colour mass agrees with the same donor paths used for the projection. The unopened candle's **own open** remains distinct from its return relative to the issue mark. The six future closes include the current forming remainder; exact intrabar trajectories are not observed targets.

Economic inputs describe recent executions, size/count imbalance, VWAP, microprice, spread and sampled quote changes over 15/30/60/120/240 seconds. Quote changes are a sampled proxy, not full-event order-flow imbalance. Both receipt time and exchange time precede the cutoff. Unknown sides, corrupt CRC inputs, insufficient fresh books, known interruptions and failed volume reconciliation retain their original exclusions.

## Calendar study: retained failure

`data/forecast-economic-direction/424b06f9df5d6a4be114/` retains the precommitted October 7–21 calendar protocol. The BTC build checked 4,122 origin windows and found 709 eligible paths; the earlier PAXG build found 479. All exclusions and per-origin input hashes remain saved.

| Partition | PAXG | BTC |
|---|---:|---:|
| Fit | 349 | 548 |
| Probability calibration | 10 | 7 |
| Band calibration | 15 | 43 |
| Test | 105 | 111 |

The pooled probability sample was 17, below the unchanged minimum 20. **No model was fitted under this protocol.** Its report remains `insufficient_pooled_history`. The initial registration was superseded before downloading data solely to fix tuple-versus-JSON-list protocol comparison; its explanation is preserved. No model parameters changed for that correction.

## Separate availability-based development fit

`data/forecast-economic-direction-development/1ea14ffa27c10b2ef60d/` is an explicitly separate development protocol. It was designed **after inspecting source availability and the failed calendar study**. It is not independent confirmation.

Its chronological 40/20/20/20 boundaries are derived only from unique input-eligible origin timestamps, grouped across both assets. Outcome values do not choose boundaries. Complete six-close paths are purged before every boundary. Model parameters, quality checks, 60% selected-call threshold and production evidence requirements were not relaxed. This split permits fitting and inspecting the new architecture; it does not rescue the original study or supply a reliability certificate.

Training used 105 PAXG and 277 BTC cases. Separate earlier probability and band periods supplied 123/131 PAXG and 139/132 BTC cases. Temperature and normalized band padding were estimated from pooled earlier calibration data; that shared calibration remains a hypothesis requiring asset-specific independent validation.

| Test asset | Cases / observed days | Economic classifier | Matched price-only classifier | Frequency / previous-colour controls |
|---|---:|---:|---:|---:|
| BTC 5m | 145 / 3 | 51.03% | 46.90% | 50.34% / 48.28% |
| PAXG 5m | 116 / 3 | 49.14% | 49.14% | 50.00% / 50.86% |

The selected calls at probability ≥60% hit **4/12 BTC (33.33%)** and **16/34 PAXG (47.06%)**. These do not support trusting the displayed high probabilities. There are too few observed test days even to calculate the existing seven-day-block exploratory intervals; the report leaves them null. These numbers are not comparable as a before/after gain against the older PAXG 45.76% cohort.

PAXG Brier error improved against the matched price-only classifier from 0.56320 to 0.54891; BTC improved from 0.51035 to 0.50688. This does not by itself establish advantage over the strongest simple baseline. PAXG path energy improved slightly (6.0809 → 6.0484), while its interval score worsened (15.7769 → 15.9675). BTC path energy and interval scores both worsened. Whole-grid coverage alone—82.76% PAXG and 80.69% BTC—does not prove a useful path when width and proper scores fail to improve consistently.

Numeric trees, donor arrays, every test prediction, calibration settings, source/protocol hashes and reports are saved. No pickle or active model pointer was published. Both the calendar failure and the scored development experiment remain in the record.

## Other input-source checks

A covering-index inventory found 377,281 XM gold quote events and 1,025 Tiingo XAUUSD quote events in the October 7–21 market-time window. XM receipts in that interval stop on October 16, so they cannot silently supply fresh reference features to the later October 20–21 test. The native book inventory contains 62,654 BTC and 51,317 PAXG samples, with whole missing collector days. More rows do not imply continuous usable flow.

Tardis documents historical Delta trades/L2 data and free first-of-month sample files at <https://docs.tardis.dev/historical-data-details/delta>. A bounded metadata inspection is saved in `artifacts/tardis-delta-coverage-20261029.json`. Its BTCUSD record ends February 21, 2026; the response inspection was partial, and neither current India-contract equivalence nor PAXG availability was verified. No historical tick subscription, purchase or market-price dataset was obtained. This is a source lead, not an approved replacement for Candlex's native contracts.

## Verification and next work

Twenty focused Python checks passed, including native-target semantics, probability/path agreement, asset donor isolation, chronological purging, input-only boundary selection, future-receipt exclusion, corrupt/unknown-flow rejection and existing portable-model/audit checks. The existing multipart deprecation warning remains. Capture stayed in app PID 20800; local readiness was ready, the queue remained empty, and protected model/plan hashes matched the registrations. No server restart was performed.

The new architecture is implemented and measured, but it is **not an accepted forecaster**. The next research requirement is informative, correctly identified trade/book/reference history with enough continuous earlier calibration and fresh per-asset test days. That data must retain clock, contract, side and gap provenance. The failed high-confidence calls make stronger confidence labels or automatic activation inappropriate. All other requested assets and intervals still require their own evidence; this turn does not claim that scope complete.
