Version 0.2 implements an initial fixed-rule diagnostic path; see [V02_RESEARCH.md](V02_RESEARCH.md). The requirements below still govern any future promotion.

# Research protocol before signal development

The first deliverable captures evidence; it does not test or demonstrate edge.
Do not treat its charts, pattern labels or small initial history as a backtest.

## Dataset contract

Keep raw source observations, normalized events, detector/feature definitions,
arrival timestamps and revisions. Pin code/dependency versions alongside each
export. The manifest records schema and calculation versions, parameters and
file hashes. Preserve exports rather than overwriting them.

Two research modes must remain separate:

1. **As observed:** reconstruct only inputs received by the decision time. For
   each instrument/timeframe/bar, choose the latest feature revision satisfying
   `available_us <= decision_time`, then select eligible market intervals.
2. **Historical reconstruction:** compute features from provider history fetched
   later. This can test price hypotheses but is not evidence that the historical
   feed was timely, unrevised or executable. Label this mode explicitly.

A backfill received today cannot be used as yesterday's as-observed feature.
Price-time labels alone do not solve this problem. Receipt time currently omits
processing/execution delay; realistic simulated decisions need an additional
latency model or recorded calculation/dispatch timestamps.

Manual levels are known only from creation onward. Archive events change their
future eligibility. Do not draw today's discretionary zones into yesterday's
training samples. Human labels need written criteria, timestamping and checks
for consistency before becoming model inputs.

## First studies

Start with one simple question: does a prior-range rejection or expansion flag
change the distribution of future returns beyond a plain momentum baseline?
Specify instrument, timeframe, sample period, hypotheses, parameters, primary
metric and stopping rules before examining the final test set.

Initially assess forward-return distributions and adverse/favorable excursions.
Do not declare executable profitability from these labels. A label beginning at
a decision needs future observations **after** that decision; if a close-triggered
entry is simulated, the same historical close is not automatically fillable.
Bars alone cannot establish the order of target and stop hits within a bar.
Use conservative ambiguity rules or higher-resolution data.

Required controls:

- Chronological train/validation/test splits with overlap purging and embargo
  based on the forward-label horizon. No random shuffling of overlapping events.
- A final untouched test interval. Version each trial and retain negative
  results; correct for multiple hypothesis searches and selection effects.
- Baselines including no-trade, simple trend/momentum and unconditional outcome
  distributions matched by session/volatility. Test incremental feature value.
- Spread, explicit fees, slippage, latency, turnover and market-specific
  financing/funding costs. Do not use midpoint returns as executable P&L.
- Block/bootstrap uncertainty appropriate to serial dependence; report sample
  size and effective independent observations, not just a win rate.
- Parameter/cost perturbation, regime and period stability, venue comparisons,
  data-quality sensitivity, and leakage audits.
- Separate instrument families. Spot-reference OHLC, token-perpetual volume and
  futures volume cannot be treated as one homogeneous event stream.

Cross-market features require a timestamp-safe backward as-of join with a
maximum permissible source age. No nearest join that can choose a future tick.
Before a lead/lag study, measure provider publication delay and clock skew;
feed construction can produce an apparent lead without an economic one.

## Promotion gate

Promote only after a frozen feature/model artifact has documented data rights,
training/validation/test intervals, costs, sample counts, uncertainty, limitations
and independent out-of-sample behavior. Follow with monitored paper observations
and drift checks. Real-time calibration and thresholds must use only prior data.
Failing to find robust incremental value is a valid result. A null model should
remain deployable. Automated execution is outside this slice entirely.

Next implementation: a paginated importer and coverage audit, point-in-time
dataset builder, versioned forward labels, then simple purged walk-forward
baselines. Do this before model complexity or probability displays.
