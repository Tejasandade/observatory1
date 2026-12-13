# Signal-engine diagnosis and BTC paper journal · 2 November 2026

The current engine is processing both BTC and PAXG. Missing recent entry alerts
were not explained by an unconfigured bot or an empty market feed. The sampled
last-day lifecycle contains new proposals and closed confirmations on both
markets, but no new actual paper admissions. Proposals are not qualifying trades:
many invalidated before entry, crossed the permitted chase band, expired before
confirmation, or could not meet net reward-to-risk after the declared costs.

For example, the latest inspected BTC 15-minute cancellation had scenario net
R:R about 0.915 against the configured 1.5 minimum; its quote also exceeded the
entry band. A closed-confirmation `candidate` state initially awaits a fresh
post-decision quote and is not an alert-ready entry by itself. No rules were
loosened and no artificial signal or real test message was generated.

## Saved evidence

`artifacts/signal-history-20261102/diagnostic.json` records a read-only journal
and configuration audit. It excludes bot tokens, chat IDs and subscriber names.

- BTC: one recorded 1h paper admission; tracking later suspended, with no resolved
  net result. It is an **unknown/interrupted** trade, not an empty history and
  not a known loss or win.
- PAXG: three recorded paper admissions with resolved outcomes. This is far too
  little evidence to establish profitable trading performance.
- Fourteen saved Telegram deliveries were successful; no queued/retry/failed
  delivery rows were present at the audit. The subscriptions enable both assets
  and all six supported entry timeframes (1m, 5m, 15m, 1h, 4h, 1d). This confirms
  recorded past delivery, not a new live test send or guaranteed future delivery.
- Latest saved decision evidence had no execution-source block and ready
  contiguous candle context across both assets' six horizons.

Diagnostic checksum:
`9281354fac4dc28defbaaac327162d18f9144c7dc8c98dc0332614295c80715f`.
Lifecycle transition counts in that report must not be counted as independent
setups, admissions or performance samples.

## Corrected journal behavior

The client previously cleared history on an asset change but did not reload it
when the history panel was already open. It could therefore display an empty
BTC journal even though BTC records existed. Rejected setups also buried the
single BTC paper trade deep in mixed setup pagination.

- Asset changes now reload an open journal; stale responses from the previous
  asset or filter are discarded. Unloaded/failed requests are not described as
  a genuinely empty archive. An open first page refreshes at most every 30s.
- The default **Paper trades · including interrupted** filter shows actual
  recorded paper entries, including interrupted and open paths. **All finished
  setups** retains the older rejected/expired/cancelled setup history.
- A per-market summary distinguishes paper admissions, resolved, unknown and
  open paths. Empty paper objects are not admissions. A closed stage without a
  finite net result remains unknown. No historical outcome was reconstructed.
- History deduplicates to the latest state before filtering/pagination. Older
  revisions cannot resurrect an active or finished trade.
- Disk reads use their own read-only connection, 2 MiB SQLite cache and query
  work budget, with at most two simultaneous history readers. They do not queue
  their disk work on the market actor. Authentication middleware still applies.

The account signal panel now exposes a small memory-only pulse per asset:
monitoring/paused/waiting for candles, ready horizons, active proposals and
currently eligible entries, plus the subscriber's Telegram pairing/worker
heartbeat state. This explains a quiet engine without turning monitoring into
a quality score or a promise of a trade.

## Verification and scope

Thirty-six distinct affected Python test cases passed, plus three Node check
files for journal switching/races, account assessment expiry and trade-card
rendering. The existing multipart deprecation warning remains. Tests cover
BTC/PAXG isolation, unknown outcomes, paper-vs-setup filtering, pagination,
read-only connections, private-route authentication and current shared reviews.

Live read-only queries returned BTC's one unknown trade and PAXG's three resolved
trades. The first measured reader took about 1.50s for BTC and 0.73s for PAXG on
this laptop; these are individual observations, not a latency guarantee.

Byte-checked rollback/release sources are retained under
`backups/signal-history-20261102`. The frozen candidate/reference producer hashes
remain matched. This is a history/diagnostic release: the entry strategy, account
rules, notification preferences and trade results were not changed. No new
profitable edge is claimed or automatically promoted.
