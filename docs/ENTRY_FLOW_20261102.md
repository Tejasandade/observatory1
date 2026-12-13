# Entry readiness and economic watch screening · 2 November 2026

The screenshot does not contain a qualified entry. A developing LONG and the
next-candle forecast are different research outputs. Neither establishes a
profitable manual order. This release does not claim to have established a
reliable profitable strategy.

## One place to read the trade state

The toolbar now has one Signals button. Advanced chart setup details remain
available from inside the desk. Entries, Watchlist and Paper trades are separate
tabs. Developing watches never appear as entry cards on the Entries tab.

The current live strategy remains paper testing, explicitly labelled. A
paper-qualified card shows its assessed entry quote, stop, target, scenario net
reward/risk, assessment expiry and entry-window expiry. Once its assessment
expires, it cannot remain an approved entry card. Historical paper positions are
not offered as new entries.

Each watch describes the actual frozen next condition. A break/retest watch needs
a later directional retest close outside its boundary, then a subsequent close
through its frozen retest extreme. Other follow-through watches need a later
completed close at or beyond the displayed trigger. A wick touch is insufficient.
Confirmation alone does not qualify an entry: a later same-source quote, entry
band, spread/grid, cost, net reward/risk, news and account checks must also pass
within the existing entry window. No thresholds or frozen core strategy rules
were loosened.

The shared assessment now carries a structured readiness checklist. The chart
and notification callback still use the same causal assessment. Missing
pre-confirmation geometry is labelled as awaiting an assessed entry quote;
it no longer looks like a contract/fee binding fault. Real fee metadata errors,
stale observations and insufficient cost allowances still fail closed.

## Necessary economic feasibility before attention

`signal_execution.opportunity` calculates whether any price in the existing
frozen band could meet the configured minimum net reward/risk. It uses current
verified product/fee observations and the declared round-trip cost scenario.
The best permitted price is the lower band edge for longs and upper for shorts.
If even that price fails, the watch is labelled economically infeasible and is
excluded from new developing-stage alerts. No target is expanded and no cost is
discounted to manufacture eligibility.

For a declared covered cost C and minimum net ratio R, the long price ceiling is
`(target + R*stop)/(1+R) - C`; the short floor is
`(target + R*stop)/(1+R) + C`. The result is rounded inward to the product grid
and intersected with the original band. This is a necessary cost constraint, not
a probability of winning or permission to enter. Current quote/fee and account
checks still apply. Fee discounts and assumed maker fills are not inferred.

The bounded read-only funnel audit inspected 4,000 recent transitions and found
228 distinct recent latest-state setups. Under current-cost feasibility, 100
were infeasible, 113 lacked a complete band/profile assessment, 10 were blocked
by other cost/geometry checks, and five had a potentially feasible band. None of
those five is thereby a live current entry or a profitable trade. The tail can
omit older low-activity setups, and applying current costs is not a historical
fill reconstruction or a profit backtest.

## Optional developing notifications

The per-user Developing watches preference is off by default, independently of
qualified paper-entry and trade-update preferences. When enabled, the existing
private Telegram outbox sends at most one notice per setup/user/bot for a new
watch, a confirmation-needed stage and a confirmed-price stage. Every notice
states WATCH ONLY / NOT AN ENTRY and gives the next required condition. A
previously notified watch also gets an ended notice if it is invalidated,
cancelled, suspended or expires. Repeated closed candles or price ticks at the
same stage do not create duplicate notices.

Before sending, current stage, expiry, subscription, market/frame filters and
account activity are rechecked. Stage-changed queued notices are cancelled.
New infeasible watches are suppressed. Universal independent watches go once to
each subscribed private chat; client-specific trade/watch audit copies retain
their existing behavior. Enabling the preference does not replay old entries.
The browser uses the same preference, with a first-snapshot baseline. No real
test message was sent and no existing subscriber was opted into these optional
watch alerts during this release.

A confirmed update with an explicit JSON null geometry could previously raise
before advancing the Telegram cursor. That case now waits for geometry without
stopping later updates. A regression test reproduces the failure. Zero explicit
null candidate geometries were found in the bounded production tail, so this is
not asserted as the cause of all previously missing signals.

## Validation and remaining strategy work

- 52 affected Python tests passed, plus six JavaScript test files/eight cases.
- Tests include exact confirmation rules, no premature fee fault, stale quotes,
  economic band boundaries for both sides, private stage dedup, cursor recovery,
  opt-out compatibility, cancellation, and separation of watches from entry cards.
- Both frozen candidate/reference producer protocols still match. The existing
  learned net-trade models did not pass their after-cost qualification, and no
  failed model was promoted. Historical studies are preserved in the earlier
  learned-trade-quality and strategy-lab reports.
- Live broker execution remains disabled. A profitable engine has not been
  achieved. This release improves necessary economic admissibility and delivery
  correctness; it does not manufacture statistical edge or replace required
  untouched chronological after-cost tests, execution stress and forward
  replication.
- Evidence: `artifacts/entry-flow-20261102`. Rollback originals and a small
  consistent workspace backup: `backups/entry-flow-20261102`. These are not a full
  market-journal backup. Before rolling back to a sender without `signal_watch`
  support, cancel queued/retry deliveries of that new kind; preserve delivered
  rows, news notices and all trade history.

Official fee/product references checked:
https://docs.delta.exchange/ and
https://www.delta.exchange/fees?tab=trading-fees.
