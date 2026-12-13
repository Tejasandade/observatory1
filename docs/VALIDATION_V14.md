# Version 0.14 validation — 5 October 2026

Scope: independent entry experiments and cost-scenario forward paper tracking
on the pinned local XM demo gold feed and Delta BTC. This release does not claim
statistical edge, calibrated forecasts, broker execution, client-terminal
portability, or account/funded-risk integration.

## Checks

- Full Python regression suite: **143 passed** (one upstream multipart
  deprecation warning), explicit isolated test directory on Windows.
- Final independent module and export checks: **16 passed** after the last
  provenance/metadata edits.
- Three Node chart suites passed: math/drawings, independent zones, live display.
  Modified JavaScript also passed syntax checks.
- Tests cover both directions, XM/BTC isolation, frozen references, held retest
  timing, failed-break and pullback detection, historical/revised/future inputs,
  missing intervals, post-confirmation quotes, unknown costs, spread/R:R/chase
  blocks, product/grid changes, entry expiry, observed stop/target/time exits,
  sampled quote outages, process restarts, profile version freezing, lifecycle
  history, API separation, and research export/hash/input/feature verification.
- A real Delta metadata response exposed decimal tick sizes encoded as strings.
  The first live attempt stopped capture on that type mismatch. The conversion
  was corrected; regression coverage now includes strings, missing, malformed,
  nonpositive and nonfinite tick sizes. That failed run is retained in
  `artifacts/observatory-v14.stderr.log`; final run uses separate logs.
- Isolated headless Chrome checks use our local app and a dedicated temporary
  profile, with no interaction with the user's browser. Checks verify live XM
  Bid OHLC/tick counts/countdown, live/closed inspector switching, zero-thesis
  autonomous monitoring, six horizon watches, honest default cost/paper state,
  conditional prediction text, client-assistant separation, BTC isolation, and
  no JavaScript exceptions. Browser-only synthetic cards verify nonempty
  independent/client previews; no synthetic thesis or signal is persisted.
- Native XM history was verified on 1h, 4h, daily, weekly, monthly, quarterly
  and annual views. On-demand 1m history expanded 600 to 900 bars within the
  3,000-bar browser limit. Analytical readiness remains separately gated by
  strict continuity/session gaps.

Live browser evidence: `artifacts/xm-dashboard-v14-qa.json`,
`artifacts/independent-assistant-v14.png`,
`artifacts/continuous-analyst-v14.png`, `artifacts/xm-live-dashboard-v14.png`.
These checks establish working presentation/capture paths, not trading efficacy.

## Release and recovery

The verified v0.13 backup remains available under
`backups/observatory-20261005T151608Z`. Release backups use
`scripts/backup.py`: consistent SQLite copies with integrity checks, a source
ZIP with archive verification, and streamed SHA-256 hashes. Secrets, provider
tokens, generated artifacts and build output are excluded from source archives.
Database archives contain market observations and local research/context;
keep them local/private. No public upload or deployment occurred.

Final local launcher logs: `artifacts/observatory-v14-final.stdout.log` and
`artifacts/observatory-v14-final.stderr.log`. The app still binds loopback only.
MT5 remains the selected read-only-code demo collector, with no order calls.

## Remaining limits

Costs are explicit user scenarios, not broker-verified fees or future slippage.
Sampling can miss intrabarrier touches; outages are unknown outcomes. XM broker
clock mapping is estimated and its historical execution validation remains
gated. Broker higher-frame continuity/session handling needs verification before
swing readiness can be generalized. Stored overlapping hypotheses and feature
counts do not establish independent statistical evidence.

The approved design's client-PC discovery/feed-profile setup and calibrated
forecast stages remain future work. Current research verification reconstructs
cited features and checks immutable evidence, but does not yet replay the entire
decision state machine. Legacy paper diagnostics remain in their own ledger.
See [implementation workflow and exact definitions](INDEPENDENT_ENTRY_ENGINE.md).
