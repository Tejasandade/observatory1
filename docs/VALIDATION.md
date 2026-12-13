# Validation record

## Current chart workstation 0.4 — 4 October 2026 (India time)

52 Python tests passed. Additional Node chart-math checks passed: EMA causality,
gap resets, bounded merges with live revisions, manual long/short target math and
ruler elapsed-time/captured-bar counts. Existing capture/research tests remain green.

Bounded history tests cover latest revisions across two archives, prior-only
feature calculation, pagination, derived gaps, missing archives, date cutoffs,
input limits and no journal mutation. A real local 300-minute-candle page read
321 native rows and prepared the response in about 0.18 seconds on this laptop;
this is a single bounded measurement, not a load/latency guarantee.

Browser checks: tall chart/Focus mode, inspector hiding, EMA/day-range overlays,
manual entry/stop/target creation and archival, flag tooltip, 300 older 15m bars
from the research archive, and live capture continuing during historical browsing.
No browser errors were observed. Test drawings are archived, not deleted.

UTC date navigation selected the stored 29 September 2026 12:00 candle correctly.
Two-point ruler returned to Cursor after completion. Narrow-screen Focus mode
kept the live quote visible, with no horizontal overflow; extra history was cleared
before the final preview. Temporary viewport overrides were restored afterward.

## Current workstation 0.3 — 4 October 2026 (India time)

**48 tests passed**, covering the original capture suite plus drawing revisions,
MTL adaptation, paper entry/expiry/cancellation/outage/restart behavior, frozen
historical cost diagnostics, shared Tiingo budgeting, calendar aggregation,
derived-view lineage, incomplete-period exclusion, OI validation/revisions,
instrument isolation, history pagination/status filters and raw OI export replay.
One installed Starlette/multipart pending-deprecation warning remains.

Actual browser checks: compact header, price and activity panes, 3m derivation
(600 minute candles -> 200 complete 3m candles), public Delta OI observations,
inspector activity bars, empty active panel with 17 preserved historical plans,
suspended-only filter, and historical plan chart overlay. No browser errors.
Long-period charts remain limited by the retained native source history.

The earlier first-slice record below is historical. Tiingo access has since been
verified, bounded historical research added, and experimental paper plans added;
none establishes a predictive edge. See V02_RESEARCH.md and README.md.

## Original 0.1 validation

Run on 3 October 2026 with Python 3.12.6 on Windows. These results validate the
first slice's engineering behavior, not predictive value or production readiness.

## Automated

`python -m pytest -q`: **26 passed**. One third-party pending-deprecation warning
from the existing environment's multipart/Starlette import; no test failures.

Coverage includes:

- UTC offsets, microsecond precision, future-event rejection, OHLC consistency,
  nonfinite input quarantine, negative volume, crossed books and spot-volume
  prohibition.
- Prior-only reference calculations, zero denominators, missing-interval
  warmup, no repainting from future bars, out-of-order arrival, duplicate
  candles, corrections and the A → B → A revision case.
- Actual Delta compact book/trade message shapes, REST sampled trades and
  provider-reported roles; documented Tiingo OHLC and quote fixtures.
- HTTP rate-limit reset handling, slow authentication retries, explicit capture
  failure on storage errors, independent data/transport freshness.
- SQLite restart replay, export checksums, source archive, immutable export
  destinations, exact feature replay and tamper detection.
- HTTP routes, empty/offline state, input validation, semantic levels,
  instrument separation, archival, host validation and cross-origin rejection.

`node --check gold_observatory/static/app.js`: passed.
`python -m compileall -q gold_observatory`: passed.
`python -m pip wheel . --no-deps --no-build-isolation --wheel-dir artifacts/wheels`:
successful wheel packaging, including local browser assets.

## Actual market connections

Network-sandbox attempts correctly failed with visible connection errors.
Authorized outbound runs succeeded against the public Delta India endpoints.

- Live product discovery, six candle resolutions, REST book and public `ob_l2`
  streaming were verified. No private API key or order operation was used.
- The first 25-second smoke run captured 2,036 normalized events and 2,021
  feature revisions, with 300 visible 1m bars and a real book.
- No trade prints arrived in that initial short window. A REST sample was
  added and verified; subsequent longer live observation also received actual
  **WebSocket trade messages**, independently of the REST snapshot path.
- A later snapshot showed 25 visible trade receipts, all selected Delta candle
  feeds available, no active feed errors, and no capture failure.
- A consistent live export at `artifacts/final-verification` contained 2,592
  normalized events, 2,042 feature revisions, 2,255 raw responses and two
  test-zone lifecycle records. Checksum verification and deterministic replay
  succeeded: projection SHA-256
  `647894d029eb43e436fee2243674273887c30c16daf857f98d4c3dd11093e3da`.
- The retained quality issue in that export is the earlier sandbox connection
  failure; historical errors are not erased when a feed recovers.

These are bounded observed results. No multi-day soak test, complete trade-tape
coverage assertion, execution-latency benchmark, provider SLA or commercial
entitlement verification is implied.

## Browser

The application was opened and operated in the Codex browser, using real live
data. Verified timeframe switching, chart rendering, prior-candle selection,
returning to the latest candle, populated book and trade panels, and the
unconfigured XAU/USD state with no substitute price. No browser console errors
were observed during these interactions.

A clearly named `UI verification zone (test)` was created through the form,
persisted, and then archived. It is no longer active. No client-supplied zone was
modified. Its audit records remain in the database.

## Still unverified

Tiingo live requests require an entitled token; none was available. GC/OANDA
adapters, full historical gap repair, session calendars, long-duration operational
behavior and all predictive/backtesting capabilities are outside this release.
