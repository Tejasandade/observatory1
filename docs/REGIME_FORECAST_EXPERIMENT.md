# Regime and multi-horizon forecast experiment — 21 October 2026

**Completed: no reliable directional improvement was established.** The live model and its original forward study remain unchanged.

The isolated experiment completed 13 rolling windows in 128.6 seconds, excluding feature construction and final candidate fitting. It used 350,548 saved PAXG minute candles and retained all three targets as separate tasks.

| Target | Scored targets | Selected policy accuracy | Frequency baseline | General model | ≥60% confidence calls | Correct |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Next unopened 5m candle colour | 49,371 | 47.11% | 46.47% | 47.21% | 94 | 49 |
| 15-minute meaningful movement | 16,397 | 39.31% | 36.80% | 39.81% | 13 | 5 |
| 30-minute meaningful movement | 8,192 | 39.12% | 37.96% | 39.12% | 0 | 0 |

Accuracy uses three classes. The 15/30-minute tasks have a wider, volatility-scaled neutral band and are not comparable to next-candle colour accuracy. All candidates failed the predeclared historical evidence checks. The extra specialist complexity did not establish an advantage over the equally informed general model.

## Changes tested

- 67 causal inputs: the existing 65 plus 60-minute efficiency and absolute price volatility in basis points. Features stop after minute four of the current 5m candle. No historical buy/sell volume or order-book events were inferred.
- Four regime groups: range/trend (fixed 0.35 efficiency boundary) and quiet/active (median volatility fitted on the training partition only). Sparse specialist logistic estimates are shrunk toward a general tree/linear ensemble.
- Training uses 60 earlier days; its final 14 days form inner model selection. Probabilities are calibrated on a separate preceding seven days. The next 14 days form each test window. All label ends are purged at boundaries.
- Training can contain overlapping movement outcomes. Selection, calibration and testing use nonoverlapping samples for each horizon, with UTC phases rotating by day. Next-colour target windows are also disjoint.
- Seven-calendar-day blocks preserve dependence. The family error allowance is shared across the three target heads. Regime subgroup results are diagnostic and were not used to cherry-pick a test-set trading filter.

## Practical meaning

Next-colour accuracy is 47.11%, versus 47.21% for the equally informed general model. The 94 calls above the fixed 60% threshold were 52.13% correct, but their adjusted lower accuracy bound was only 37.21% and selected-call calibration error was 0.104 (criterion ≤0.08). These results cannot support reliable calls. The earlier experiment used a slightly different eligible set (49,415 versus 49,371 here), so its numbers are not a paired improvement claim.

The 15-minute policy made only 13 selected calls, five correct. The 30-minute policy made none. Probability error improved over a simple frequency baseline in some comparisons; that is insufficient for directional qualification.

## Cost scenarios

These are hypothetical price-return scenarios, not broker fills or account returns. Entry is delayed until the minute following the input cutoff. Stops use 1R of prefix-known volatility, targets 1.5R, and exit otherwise occurs at the horizon. Stop gaps receive the worse opening price. If both barriers are touched inside one minute, the result remains a lower/upper interval.

Assumed all-in round-trip costs are 0, 5, 10 and 20 bps. These are sensitivity assumptions, not the client’s verified fee, spread or funding schedule. At 5 bps cost, the next-colour calls averaged -5.16 bps and the 15-minute calls -4.80 bps under this bracket scenario. The 30-minute policy had no selected trades. No profitability claim is made.

## Later evaluation without continuous laptop uptime

The candidate was frozen before a reserved later-data window: **22 October 2026, 05:30 AM IST through 05 November 2026, 05:30 AM IST**. These dates are not a promised qualification date. Existing history and related outcomes have already been inspected, so the historical results remain exploratory.

When the laptop is available, run:

```powershell
scripts/check_forecast_candidate.ps1 -Download
```

This fetches only public PAXG minute candles for the reserved period plus four hours of context into a separate small cache. It does not require continuous capture or a VPS. It verifies the frozen candidate and plan, replays them on the new dates without retraining, and saves a new report. A partial download stays collecting. More data may be checked later with the same command. No heartbeat or scheduled process was created.

The later test requires 95% usable candle coverage, at least ten distinct test dates, and target-specific counts (1,000 next-colour, 500 15-minute, 250 30-minute). Confidence calibration, selected-call counts and adjusted comparison checks still apply. It cannot grant the separate live-issued flow certificate or enable orders. Final downloaded candle revisions are not historical receipt-time proof.

Before later targets exist, the checker reports awaiting_new_candles and makes no network request. Its first possible next-target check is 22 October 2026, 05:40 AM IST.

## Client interface and saved artifacts

Quant → Why this outlook? shows the completed historical comparison. The display has no authority to promote a forecast, and remains separate from the live study’s progress.

- Study: `data/forecast-research/regime-b4880730b4380ae6b546/`
- Frozen model: `candidate.json.gz` and `candidate-manifest.json` in that directory.
- Fold records: 39 pairs of compressed predictions and hash manifests.
- Report: `report.json` in that directory.
- Audit: `artifacts/regime-b4880730b4380ae6b546-validation.json`
- Environment: `artifacts/regime-b4880730b4380ae6b546-environment.json`
- Runners: `gold_observatory/regime_study.py`, `scripts/check_forecast_candidate.py`

A preflight-only plan was preserved when sample minimums for the separate 14-day replay were corrected before any folds were trained or scored. No completed result or live trial was reset.

Validation: 31 backend/research checks and 13 interface checks passed. All 39 prediction hashes, chronology boundaries, nonoverlapping evaluation targets, score/cost arithmetic, frozen model hashes and unchanged live manifests were independently verified.

Method references: [scikit-learn calibration guidance](https://scikit-learn.org/stable/modules/calibration.html) for separate training/calibration data; [Delta’s fee page](https://www.delta.exchange/fees) for consulting the actual current contract/account schedule rather than treating sensitivity assumptions as verified fees.
