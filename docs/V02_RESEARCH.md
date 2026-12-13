# Version 0.2: autonomous experiments and promotion boundary

## Frozen hypotheses

`paper-hypotheses-v1` defines two simple testable candidates: prior-20-bar range
rejection with close-location confirmation, and close beyond the prior range
with directional efficiency >= 0.4. Bars with range > 3 prior ATR are excluded.
Stops are beyond the setup candle plus 0.15 prior ATR, at least 1 ATR away, and
no more than 4 ATR away. Target is 2 initial risk units; prices use a 0.01 grid.
This grid matches the verified Delta product; it is not a broker order contract.
The entry band is +/- 0.25 initial risk. These are arbitrary frozen hypotheses,
not optimized parameters or claims that 2R is the correct target for the market.

Hold limits: 20 bars on 1m; 12 on 5m; 16 on 15m; 12 on 1h/4h; 10 on 1d.
Manual drawings, MTL annotations, other venues and future bars are excluded.

## Live paper path

One pending/active plan per instrument/frame. Only a newly observed live candle
close within 120 seconds may create a plan. Backfill, corrections, duplicate
intervals and startup replay cannot retroactively create live plans. Decision
time is recorded separately from bar time and feature availability.

An entry needs a same-instrument bid/ask event after decision creation and no
more than 15 seconds old, with spread <= 10% of planned risk. Long enters at
displayed ask, short at bid. Price outside the entry band cancels rather than
chases. No eligible quote within min(frame duration, 120s) expires the entry.

Long exits use subsequent bid, short exits use ask. A gapped stop uses the
observed worse price, not an ideal stop fill. Targets are observations, not order
fills. A >45-second quote gap or process restart suspends open plans; no invented
profit/loss crosses an unobserved path. The live ledger reports gross R only;
fees, execution slippage and funding are not modeled. This is not a live-account
simulator and should not be used to estimate deployable performance.

## Historical diagnostic path

Public Delta candles are imported to a separate database, preserving raw pages,
receipt timestamps and historical flags. Latest candle revisions are used for
historical reconstruction. They are not misrepresented as as-observed data.

Rules are evaluated separately against a momentum baseline. Chronological
partitions are 50% development, 25% validation, 25% diagnostic holdout. This is a
fixed-rule evaluation, not model training or an implemented walk-forward fitting
pipeline. No parameters were selected from the final partition. All strategies
and cost scenarios, including negative results, remain in the run report.

Entries use the second following candle's open to avoid assigning the signal
close or a next-open price before collection latency. They must remain inside
the entry band. One position per rule/frame; full possible horizons crossing a
partition boundary are purged. Intrabar stop/target ambiguity resolves stop
first; adverse opening gaps cross stops at the open. Outcomes crossing missing
intervals are omitted as unknown; this missingness can cause selection bias.

1/3/6 bps all-in round-trip cost assumptions are stress scenarios, not account
fees. Financing/funding, actual spread history, sizing, simultaneous timeframe
exposure and exact order execution remain absent. Daily/swing sample sizes are
especially small. Do not aggregate frame results into a portfolio return.

Reports include trade rows, input-revision digest, rules/evaluation code hashes,
sample counts, net-R mean, win rate, drawdown, ambiguity counts and a seeded
moving-block bootstrap interval when >=30 trades. Bootstrap intervals are
descriptive and do not correct for all research selection or regime dependence.

## First run: 3 October 2026

33,251 candles: 10,077 one-minute (7 days), 8,639 five-minute (30 days), 8,640
15-minute (90 days), 4,320 hourly (180 days), 1,350 four-hour and 225 daily
(225 days requested). Coverage records identify one missing interval in each
of the 1m and 5m series; the importer never forward-fills them.

At 3 bps, final-partition rejection / breakout means were:

| Frame | Rejection n / mean net R | Breakout n / mean net R |
|---|---:|---:|
| 1m | 25 / -1.491 | 34 / -4.734 |
| 5m | 27 / -0.892 | 13 / -1.622 |
| 15m | 30 / +0.039 | 19 / -1.361 |
| 1h | 22 / -0.075 | 9 / -0.190 |
| 4h | 5 / -0.848 | 2 / +0.051 |
| 1d | 1 / -1.018 | 1 / -0.304 |

The 15m rejection mean's descriptive 95% block interval was approximately
[-0.329, +0.388] R. The 4h breakout sample was only two trades. Neither supports
a positive-edge claim. No model was promoted. A high nominal win rate alone
would also not justify promotion. Cost sensitivity makes tight stops on a quiet
token venue particularly problematic.

## What remains before trusted signals

Reliable entitled data for the client's actual execution instrument; longer
independent histories and multiple regimes; calibrated session and news inputs;
point-in-time cross-market joins; model/experiment registry; nested chronological
selection, walk-forward fitting and untouched future tests; verified costs and
funding; execution-aware paper observation; drift/failure monitoring; independently
reviewed promotion criteria. Institutional quality is an objective, not a status
granted by adding terminology or an ML library.
