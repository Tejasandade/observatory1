# Release 0.18 validation - 6 October 2026

This release changes chart presentation and captured-trade views. It does not
promote a trading strategy, add a success probability, or enable broker orders.

## Automated checks

- Python: 191 tests passed. The only warning is the existing python_multipart
  import deprecation in Starlette.
- JavaScript: chart math, live display, drawing tools, flow conservation and
  chart-zone checks passed; changed modules passed Node syntax checks.
- Regression coverage includes Delta decimal tick sizes supplied as strings,
  total = buy + sell + unknown, REST trade-sample exclusion, empty second
  intervals, tied/backward timestamps, stable tick groups after restart and
  captured views staying outside native research features. The price timer also
  distinguishes fresh forming-price updates from older REST activity snapshots.

## Isolated browser checks

1366, 1920 and 3440 pixel widths were exercised. The final 1366 and 3440 checks
verify the grouped controls, pointer drawing creation/movement/lock/archive,
31 interval presets, readable footprint zoom, inspector scrolling, two/four
simultaneous panes and closing back to one pane. No horizontal overflow or
JavaScript exceptions were recorded. The 3440 check additionally injects a
native candle rollover, verifies the companion retrieves the newly confirmed
close, retains the newer forming bar and preserves the zoom span while following
new bars. Temporary fixture profiles can retain locked Chrome cache files during
Windows cleanup; cleanup tolerance does not suppress test assertions.

## Authenticated public pilot

Isolated owner browsers verified the HTTPS pilot at 1920 and 1366 pixels. The client account and saved
client drawings/theses were not used or edited. The test signs out afterward.

- Anonymous trade-flow and guide requests returned 401; authenticated reads
  returned 200. The guide served as application/pdf.
- PAXG, BTC and XM each loaded 600 native candles, rendered prices inside their
  scales and showed varying activity values. BTC remained independently scaled.
- Display and Alerts aligned exactly; no Feed control or header countdown;
  Flags/MTL controls remain accessible inside Display.
- Native history pages returned 300 earlier minute bars and 100 bars around an
  earlier requested week. These checks prove those pages, not unlimited history.
- Actual Delta receipt totals reconciled with buy/sell/unknown. Both feeds had
  sub-second receipt ages at the validation snapshot.
- The public footprint rendered captured sell/buy cells; two simultaneous panes
  displayed PAXG and BTC; 10-received-trade and 5-second views loaded with native
  1m analysis explicitly labelled. No browser exceptions were recorded.

Snapshot evidence (quantities are venue contracts and change continuously):

- delta:PAXGUSD: 1436 received trades across 21 minute buckets; buy 445,318, sell 470,706, unknown 0; total 916,024; receipt age 0.406s.
- delta:BTCUSD: 2991 received trades across 21 minute buckets; buy 74,208, sell 51,106, unknown 0; total 125,314; receipt age 0.455s.

Detailed JSON and screenshots are in artifacts/public-workbench-v18-1920.json,
artifacts/public-workbench-v18-1366.json, artifacts/workbench-v18-qa-1366.json
and artifacts/workbench-v18-qa-3440.json.
The client guide has 13 pages; its new workspace and flow pages were rendered
and visually checked before delivery.

## Practical limits

- Pressure estimate uses bar activity and OHLC close location; it is not
  measured buy/sell volume or an exact clone of a protected indicator.
- Measured flow/footprints/seconds/ticks use captured Delta websocket receipts,
  not reconstructed historical candle volume. Coverage remains unverified;
  unknown side, partial first buckets, stream/restart gaps and query budgets
  are disclosed. Tick groups count received trades, not quote ticks.
- Native historical availability remains provider/terminal limited. Browser
  windows and receipt queries are bounded for responsiveness.
- XM activity remains broker tick volume. No verified XM executions, COMEX
  tape, global gold volume or centralized gold order book are invented.
- Drawing tools and inspector belong to the main pane; Make main exchanges a
  companion's symbol/interval with the main pane. Each companion has its own
  scale, live connection, history and activity controls.
- Alerts are one-shot tests of fresh observed same-market quote crossings.
  New/gap/restart baselines require a subsequent crossing. Notices need an open
  signed-in browser; the collector/server must run. No email or broker orders.

References: [Delta API](https://docs.delta.exchange/) and the
[protected Octopu$ pressure indicator](https://www.tradingview.com/script/wgoAmekR-Volume-BUYxSELL-Pressure-by-Octopu/).

Backups: the source before this release and a full verified SQLite snapshot are
retained under backups/. A final source-only release snapshot includes the
completed code, tests and guide. Secrets and transient browser profiles are
excluded by the backup script.
