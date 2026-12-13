# Version 0.8 validation - 4 October 2026

## Automated verification

- 73 Python tests passed, including seven new tests for registry validation,
  explicit BTC packet routing, mismatched-symbol rejection, full-workspace market
  isolation, OI corrections/history/replay, additive legacy-schema migration,
  per-market product discovery, BTC API routes and refusing gold tick assumptions
  for BTC historical diagnostics.
- Existing Node chart-math and chart-zone checks passed. Both changed JavaScript
  files passed syntax checks.
- Async and local HTTP tests were run outside the restricted sandbox because
  sandbox socket tests stalled. No broker orders or private account calls occur
  in these tests or the implementation.

## Live verification

Final read-only API checks at 10:19 UTC are archived in
`artifacts/live-check-v08.json` (checker: `artifacts/verify_v08.py`).

| Market | Native 5m candles | OI intervals | Tick | Book/tape | API snapshot |
| --- | ---: | ---: | ---: | --- | ---: |
| Delta PAXGUSD | 600 | 531 | USD 0.01 | Separate PAXG book and 25 recent receipts | 347 ms |
| Delta BTCUSD | 362 | 362 | USD 0.5 | Separate BTC book and 25 recent receipts | 205 ms |
| Tiingo XAUUSD | 600 persisted | Unavailable | No verified execution tick | Unavailable; no substitute book | 261 ms |

These timings are spot observations, not load benchmarks or guaranteed latency.
Queue depth was zero, capture was running and no fatal error was recorded.
Tiingo's selected 5m channel was correctly labelled stale under the shared
conservative quota; persisted bars were not presented as fresh quotes. BTC paper
eligibility was false. An older BTC page was empty because this was initial
bounded capture; the service made no deep-history download on chart demand.

## Browser checks

Verified switching BTC -> Tiingo -> PAXG -> BTC: title, quote, selected book/tape,
capability notices, disabled BTC paper panel and filtered research display follow
the market. Gold research is not displayed as BTC performance. BTC volume activity
bars use venue contracts; no volume/OI is invented for the reference feed.

Responsive DOM checks at desktop (1345 CSS px content) and the default compact
viewport (561 CSS px) found no horizontal document overflow. The desktop chart
width was approximately 961 px; compact chart width approximately 477 px. The
temporary desktop viewport override was reset. Browser screenshot evidence is
`artifacts/multi-market-v08.png` at the normal pane size.

## Preservation and limits

Pre-change source/database backup: `backups/observatory-20261004T095201Z`, integrity
and source hashes verified. A final source/database snapshot was also created
after validation. Credentials are excluded by the existing backup process.

No MT5 connection, account monitoring, firm risk rules, automatic execution,
calibrated probabilities or validated BTC signal model was added. Live trade
receipts remain unsequenced and may contain gaps/duplicates. BTC journal traffic
increases disk use; retention/segmented archives and larger-scale load testing are
future work. See `MULTI_MARKET.md` and `CLIENT_FEED_ROADMAP.md` for the boundaries.
