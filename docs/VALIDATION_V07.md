# Independent chart-zone validation, version 0.7

Pre-change recovery snapshot: `backups/observatory-20261004T085705Z`.
Source ZIP and SQLite backups verified, secrets excluded. Version 0.6 remains
recoverable. Existing client drawing records were not changed by this release.

## Automated evidence

66 Python tests passed. Six new checks cover: independent custom MTL state rules
(including skipped inside bars), parity of bounds with same-frame leg detection,
prefix/as-of lifecycle behavior, bullish/bearish mirrors, missing data reset and
uncertainty, instrument/timeframe/completion isolation, receipt and price revisions,
600-bar/120-zone bounds, complete derived intervals, cache invalidation and no
mutation of candle/paper journals during projection.

`node tests/chart_zones.test.cjs` passed: independent layer switches, confirmation
geometry, local hide/restore, filled FVG versus open origin, terminal endpoint,
lifecycle filtering and timeframe selection. Existing chart math checks also pass.
Chart JavaScript syntax checked. Full Python suite needs local test-server socket
access; the sandboxed run was stopped when it hung, and the permitted run passed
in 13.52 seconds. One existing Starlette multipart deprecation warning remains.

## Live evidence

`artifacts/live-check-v07.json` records read-only localhost projections and public
BTC product discovery. Four sampled state responses took 80–221 ms, including
derived interval setup, on this laptop at that time. This is a spot measurement,
not a latency guarantee. Delta 15m returned 451 bars, 59 custom FVGs, two untouched
and 57 filled; 5m returned 600 bars and 76 candidates. Each selected market/frame
was isolated. No active drawings were present, yet FVGs were returned. No fatal
capture error occurred. Tiingo retained an uncertain path where coverage was
missing; no prices or bars were invented.

Browser checks use the actual local feed, not synthetic chart candles. Tested
default 576px viewport and 1360px desktop breakpoint: no document-width overflow,
explicitly opened scrollable menus, and drawing properties remained closed when
selecting a current-chart FVG. MTL was switched off; the independent overlay still
rendered. Clicking a bearish 15m gap showed 4164.30–4171.70 and its separate
4171.70–4183.50 origin proxy. Delete reduced the visible FVG count from two to one;
Restore returned it. Origin visibility was independently tested. Changing to 5m
changed the scan; All recent and a maximum of ten limited the displayed set.

## Limits

Retained complete candles only, maximum 600; adding old browser history does not
expand the detector. Initial state starts at retained-history left edge. Latest
stored revisions and observed current lifecycle are not a point-in-time backtest
or persisted signal feature. Boxes begin at confirmation, terminal endpoints are
observed candle closes, and volume/execution/intent/edge is not inferred. No
separate confirmed client OB algorithm exists; this is an origin-candle proxy.
No changes to autonomous paper rules, MT5 connectivity or BTC ingestion.

Verified preview: `artifacts/current-chart-zones-v07.png`. The normal browser
viewport was restored after breakpoint checks. Current FVGs remain enabled;
origin proxies are available separately. Service restarted with authorized
feeds using the existing secure launcher. No credentials were exposed.
