# Independent entry engine — version 0.14

The primary **Entry assistant** now runs on XM demo gold and Delta BTC without
drawings, a client thesis, a browser window, or a language-model subscription.
**Client levels** remains a separate assistant. The local application and its
collectors must remain running; keep the pinned XM demo MT5 terminal connected.

This release implements steps 1 and 2 of the approved
[decision-engine design](AUTONOMOUS_DECISION_ENGINE.md). Automatic client-terminal
setup and statistical model promotion are later stages. The current collector
still verifies this machine's selected XM demo account/server, symbol and clock
estimate. Do not give this configuration to a different account or computer.

## What the trader sees

Every supported market has six independent watches: 1m/5m for scalp, 15m/1h for
intraday, 4h/daily for swing. A watch can be scanning, developing, awaiting a
confirmation, a candidate, blocked, or paper active. Finished setups disappear
from the active area and remain in paged history. Continuous monitoring does
not imply continuous entry opportunities.

Live quote previews show the current ask for a long / bid for a short and the
corresponding risk geometry. A provisional forming candle can cross the proposed
confirmation price, then return before close. The preview cannot advance the
confirmed state or create a paper entry. XM completed candles retain the existing
30-second admission delay; this is confirmation-based assistance, not a
zero-latency intrabar execution model.

Each setup card names its conditions, direction, frozen reference, structural
stop, objective, entry band, expiry and reason for waiting/blocking. **Show
conditional levels** puts these levels on the matching chart. The **Prediction**
card now shows active conditional next-move scenarios alongside the unchanged
fact that statistical edge is unknown. These are hypotheses with levels and
invalidation conditions, not calibrated forecasts or optimal entries.

## Reproducible first experiments

All features use 20 prior strictly contiguous bars. Prior ATR excludes the
signal candle. A seed must be a new live completed bar available now, no older
than 120 seconds; backfills, revisions and startup history cannot seed an entry.
The collector must be healthy and the product tick size known.

1. **Range break + held retest.** A close beyond the prior 20-bar boundary
   freezes that range. Within six later bars, a directional retest candle must
   touch within 0.15 prior ATR of the broken boundary and close outside it.
   A subsequent close must cross the retest extreme by one product tick. A
   close back through the boundary before that held retest invalidates the watch.
   The objective projects one original range width beyond the broken boundary.
2. **Failed break + reclaim.** A candle exceeds a prior range edge, closes back
   inside, has the expected directional body and closes in the directional
   outer 40% of its own range. A later close must pass its extreme by one tick.
   The objective is the opposite edge of the frozen prior range.
3. **Directional pullback.** The preceding completed feature has directional
   efficiency at least 0.4 and positive/negative net movement. A counter-direction
   candle defines the pullback extreme; a later close through its opposite
   extreme is required. The objective is the frozen prior directional range edge.

These thresholds are declared experimental constants, not optimized evidence of
an edge. Seed candles larger than three prior ATR are excluded. All three
families use the relevant setup/retest extreme plus a 0.10 ATR stop buffer.
Break/retest stop geometry is established when the retest is observed; the
original range/objective remain frozen. Stops round outward and objectives
toward entry on the product grid. No target is expanded to manufacture R:R.

Only one ongoing experiment per market/timeframe is allowed. Different horizons
can overlap or disagree; there is no untested multi-timeframe voting rule or
portfolio/capital allocation model. A new setup waits for a new eligible close.

Strict continuity deliberately exposes missing intervals. Broker weekends and
session gaps can prevent higher-timeframe readiness, even with many historical
candles. Native history coverage is not the same as analytical readiness. A
verified session/DST model is needed before relaxing that rule for broker swing
research. BTC's continuous market can supply these intervals naturally.

## Candidate and paper gates

After closed follow-through, the engine waits for a quote observed **after** the
decision. Both market and receipt ages must be between zero and five seconds.
The permitted band extends 0.35 frozen ATR beyond the confirmation price.
A quote beyond that band cancels the opportunity: do not chase it. Structural
invalidation before entry cancels the watch; prices must match the verified
product grid, risk must be at least three ticks, and reward must be positive.
Spread must be no more than 10% of the risk distance.

Open **Paper capture & cost scenario** for the selected market. Declare a
round-trip allowance in USD price units for fees, slippage and financing, a
minimum scenario net R:R, and whether to record qualifying paper entries.
Defaults are unknown costs, 1.5 minimum R:R, and paper capture off. Blank costs
block qualification. Zero is allowed only as an explicit zero additional-cost
scenario; it is not assumed to be the broker's actual cost. There is no safe
universal allowance for different account types/holding periods.

Long entries use ask and short entries use bid. Spread is already reflected in
the opposite-side exit, so the additional allowance does not include spread
again. For risk distance `r`, reward `w`, and additional allowance `c`, scenario
net R:R is `(w-c)/(r+c)`. Already entered paper paths freeze their cost profile;
editing it affects later admissions only. Cash sizing, leverage, margin,
account balance and funded-firm limits are not connected.

A qualifying entry window is at most 120 seconds (one minute for the 1m watch).
Paper holding windows are 20/12/16/12/12/10 bars for 1m/5m/15m/1h/4h/daily.
The first observed eligible opposite-side quote at/through stop or target closes
the path at that observed price, allowing overshoot. Holding expiry exits on the
first usable quote. The engine records gross R, scenario net R, and sampled
favorable/adverse excursion in price units. These are simulated quote outcomes,
not actual executions, tick-complete excursions, cash profits or portfolio returns.

An observed gap greater than 15 seconds, unusable clock/collector, changed
specification, missing confirmation interval, or process restart suspends an
affected experiment. A suspended paper path has **no invented win/loss**. No
OHLC reconstruction fills the gap. Quote snapshots are sampled; sub-sample
barrier crossings remain unobservable even when no longer outage occurs.
Broker history downloads can temporarily block its worker and suspend a watch.

## Shared evidence and research

XM supplies broker Bid candles, bid/ask and quote-update tick counts. Tiingo is
separate OTC reference evidence. Delta PAXG is a separate tokenized-gold venue.
Their prices and volumes are never averaged/summed; no untested cross-feed vote
controls an XM entry. BTC evidence is scoped to BTC. No centralized gold trades,
COMEX volume, broker depth or institutional intent are invented.

Schema 5 adds append-only `decision_evidence`, `autonomous_updates`, and
`cost_profiles`. Eligible live close evaluations and state-changing quote
decisions cite known normalized revisions, full feature inputs, source context,
quote basis/times, product specification, UTC calibration, versions and parameters.
Waiting, blocked, invalidated, expired, cancelled and unknown-path states remain
available for analysis. Live previews do not rewrite the journal.

The local evidence viewer displays the frozen snapshot. Exports include these
tables and the implementation archive. Verification checks file hashes, decision
and profile hashes, source-event availability, and deterministic current/prior
feature reconstruction. It does not yet replay the entire decision state machine
or establish statistical performance. Legacy paper hypotheses and historical
diagnostics retain their separate model/ledger and are labelled **Legacy paper**.

History statistics show counts and mean cost-scenario net R on resolved forward
paths. Small, overlapping episodes are not independent validation evidence;
unknown paths and missed entries must remain in the analysis. No probabilities
are assigned. Next stages require session/clock verification, complete outcome
definitions, chronological walk-forward tests with overlap separation, baselines,
cost robustness, an untouched test period, calibration and prospective validation.

Client PC delivery remains gated on a portable local setup workflow and tests on
the selected terminal/server. It must identify the connected terminal/symbol,
save a distinct feed profile, keep passwords in MT5, never silently log in or
switch accounts, verify specifications and clock mapping, then reconnect safely.
The present loopback-only server is not a public cloud deployment.
