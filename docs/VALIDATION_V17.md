# Chart workspace 0.17.0 - 6 October 2026

Delta PAXG is the default chart. This release changes the chart workspace,
history browsing and quote alerts. It does not enable paper entries, orders,
calibrated forecasts or new research eligibility.

## Verification

- The implementation's initial full Python regression run passed 185 tests.
  After the final history budget, alert and interval changes, the relevant
  chart/history/access suite passed 48 tests, with one upstream multipart
  deprecation warning.
- Node checks passed for chart geometry, causal custom EMAs, gaps, history
  bounds, manual plans, Fib, live display, 90% body markers, magnets and
  conservation of estimated pressure/profile activity. Modified scripts passed
  syntax checks.
- Isolated browser fixtures at 3440 and 1366 pixels verified chart size,
  compact rail, no horizontal overflow, 101 interval options, pressure panes,
  actual pointer placement of single/two/three/multiple-anchor drawings,
  movement, saved locking, edit/hide/restore/archive and BTC scaling. No
  JavaScript exceptions were observed. These fixtures never edited the client
  workspace.
- Actual public HTTPS owner sign-in and protected guide access passed. PAXG,
  BTC and XM each displayed 600 retained candles, visible price scales and
  varying source-labelled activity values at both widths. PAXG's price-axis
  countdown was visible. Switching markets reset manually fixed scales.
- The authenticated older PAXG page returned 300 candles. A request older than
  the saved 1-minute archive downloaded 121 native rows from Delta, returned
  100 chart candles and used the separate research archive. Unit tests verify
  imports do not enter the live decision journal and respect provider
  Retry-After pauses.
- Anonymous chart-history, chart-alerts and guide requests were denied.
  Trader alert permissions and viewer write denial were checked. Public tests
  used the owner account only; no client login, drawings or alerts were changed.
- The 12-page PDF guide was rebuilt, text/page counts verified and changed
  pages rendered and visually inspected.

## Limits retained

The 10,000-bar browser window is a memory bound, not a promise of unlimited
provider coverage. Derived intervals require complete inputs. Native seconds
and tick charts, true bid x ask footprints, measured whole-candle aggressive
buy/sell totals and simultaneous multi-pane layouts are not implemented.

Pressure, candle bubbles, volume-width candles and range profiles are explicitly
bar-based displays. Profile allocation is approximate. Candle colour is not an
aggressor classification. XM tick volume remains broker quote activity; Delta
volume, depth and trades describe its perpetual venue, not COMEX or global gold.

Quote alerts are one-shot measured crossings. Gaps/restarts reset their
baseline; an open signed-in browser is required for visual notifications.

The protected pilot runs on the owner's laptop. A restart replaces the
temporary public URL; sleeping/shutting down the laptop interrupts access and
collection. Existing application accounts are retained. The owner-controlled
MT5 terminal stays a separate read-only broker reference.
