# Client thesis entry assistant — version 0.10

The trader supplies direction, a zone, trade horizon, intended target, hard
invalidation, confirmation interval, watch expiry, minimum estimated net R:R
and a price-equivalent round-trip cost allowance. A weekly thesis may use 5m
entry confirmation; its weekly direction is not inferred from the 5m candle.
Horizon is metadata in this version, not a calibrated holding-period model.

Select a horizontal level or rectangle and click **Use for entry**, or enter a
thesis directly. The zone is copied, not dynamically linked: moving the drawing
never silently changes the monitored hypothesis. Edit / re-arm creates a new
version and resets the evidence. No screenshot levels are automatically armed.
OANDA XAUUSD, broker XAUUSD and Delta PAXGUSD are different feeds/instruments.
Never move exact entry, stop or target levels between them without verification.

Each active card also shows fresh bid/ask, midpoint distance and whether the
quote is inside, above or below the zone. This live proximity observation is
separate from completed contact/reclaim evidence; it cannot confirm an entry.
Quotes with modest clock lead may be displayed with a warning, while entry
qualification requires a non-future event timestamp.

## The first falsifiable rule family

1. An eligible completed candle overlaps the supplied zone.
2. A completed directional candle closes above the zone for a long, or below
   it for a short. The contact candle itself may also be this reclaim candle.
3. A **later** candle closes beyond the reclaim candle's high (long) / low
   (short) within three confirmation intervals. Another reclaim can update the
   reference while waiting; each update is audited.
4. A fresh same-market quote supplies ask entry for longs or bid entry for
   shorts. Quote event and receipt must be at/before decision time and no more
   than 15 seconds old. Provider clock discrepancies therefore block entry.
5. Entry must remain beyond the zone and no more than 0.5 prior ATR beyond the
   confirming close. Spread must not exceed 10% of the risk distance. These
   constants are research hypotheses, not optimized/validated thresholds.
6. Net R:R must meet the client's minimum. If costs are unknown, qualification
   is blocked. The target and stop are never moved to improve the ratio.

The entry window lasts three confirmation intervals. Losing the reclaim resets
the confirmation; a bounce cannot qualify using an old broken setup. Missing
closed intervals reset contact/reclaim evidence. A restart also resets unfinished
setups because the missing path is unknown. Invalidated, expired and target-reached
theses stay terminal after restart until the trader explicitly edits / re-arms.

Hard invalidation is literal: an eligible candle extreme or fresh exit-side quote
crossing the supplied threshold cancels the watch. This is one policy; testing
close-based invalidation and volatility buffers requires separate versioned rules.
Target reached is a reason to stop looking for a fresh entry, not a profit record.

## Causality and risk geometry

Only complete native 1m/5m/15m/1h candles that **start after arming** can create
new entry evidence. Historical backfills, revisions, stale/future bars and data
received after the decision do not qualify. Historical bars can supply ATR and
reference context once actually available. Twenty prior contiguous bars are
required. Developing candles are never confirmation evidence.

For a long, risk = ask entry − client stop; reward = client target − ask entry.
For a short, risk = client stop − bid entry; reward = bid entry − client target.
Gross R:R = reward / risk. Estimated net R:R = (reward − cost) / (risk + cost).
The user allowance is round-trip fees, slippage and financing in quoted price
units per exposure unit. Bid/ask entry already incorporates entry spread; do
not add it again. This is a conservative assumed cost model, not a guarantee
of an executable fill, broker lot sizing, or cash P&L. Zero is an explicit cost
assumption, not evidence of free trading.

Audited records include thesis/version, rule version/parameters, arming/assessment
times, contact/reclaim/confirmation events, ATR feature and its reference events,
and quote provenance for qualifying plans. Entry transitions are append-only;
the displayed quote plan updates, while a stored candidate retains the quote at
which its state first qualified. No fills, execution orders, win rate, likelihood
or statistical edge are inferred. Theses and assessments are included in research
exports alongside the raw/event/feature journals.

## How this helps the trader

It turns “gold may rise from my weekly level” into a monitorable hypothesis and
an entry checklist. It can say *contact but no reclaim*, *reclaim but no later
follow-through*, *confirmation but poor costs/R:R*, or *price moved too far;
do not chase*. Waiting for confirmation can miss immediate moves and still lose
after entry. That trade-off must be measured against earlier entry models.

Next research: compare reclaim/follow-through with break-and-retest and other
explicit triggers; label their failure, adverse/favorable excursion and time to
target; model broker spread/slippage/financing; walk-forward validation and an
untouched test set. We should choose the simplest robust model supported by
these results, even if it disagrees with the client's pattern names.

## Live versus confirmed observations

The inspector defaults to **Live**: developing OHLC, range, wicks, return from
open, location inside the current range, prior closed ATR, countdown and snapshot
age. Volume is a provider accumulated snapshot. Comparing it to prior full-bar
mean is explicitly not time-normalized activity or final relative volume. No
forming OI is currently available; closed OI stays in Closed mode. A click on a
historical candle switches to **Closed**. Global context/evidence stays on the
latest confirmed bar rather than silently following that historical selection.

The current live feed is sampled/streamed market observation, not a complete
tick archive or a guarantee of zero delay. Unsequenced trade receipts can have
gaps/duplicates; no invented cumulative delta or institutional intention is used.
