# Candlex workspace upgrade and system review

28 October 2026 · observations use IST unless explicitly marked UTC.

## Delivered workspace changes

- The bottom history strip is now a **History** popup in the chart toolbar. Its existing Older candles, date jump and clear-history handlers are retained. Paging by scrolling left still works.
- **Hide header / Show header** is saved in this browser. **Alt+H** also toggles it outside text fields. A small restore button remains accessible when another pane is maximized. A 1600 × 1000 rendering check measured **48 px more canvas height** after hiding the header.
- Every secondary pane now has **History with UTC jump, Fit, Latest, Focus, Alerts, Entry, Inspector and Quant**. Alerts and entry tickets use that pane's market and price scale. The Inspector follows that pane's crosshair.
- Secondary Quant uses the same automatic source/target policy as the main Quant desk. It supports held windows, next-close ranges and latest scenarios. It fetches only while open or projecting; it requests comparison for its own interval, aborts obsolete requests, and releases polling when the pane closes.
- Secondary Display now also has configurable EMA periods, closed 90%-body annotations, activity bubbles, drawing locks, text/style/profile properties, a show/hide drawing list and a clear-ruler action. Existing drawing tools, footprint style, volume width, activity choices and previous-day references remain available.
- **Workbench** on a secondary chart opens its market and interval in the main Replay, A–B MTL or liquidity/appearance workspace. The former main market moves into that pane, and its pane preferences are preserved. These advanced workspaces are still shared main-chart modules; simultaneous independent replay/MTL/depth sessions have **not** been implemented.
- Activity pane sizing now adjusts after grid resizing, so a chart created before the four-pane layout settles does not retain a compressed activity pane.

The Observatory colours, chart surfaces, square controls and drawing rail are retained. No prediction values, trading rules or execution permissions were changed.

## SMC / ICT display options

Open **Display → SMC / ICT · market structure** on any chart. **Structure** enables BOS, MSS/CHoCH and sweeps together; **Clear** switches the layers off. All layers are initially off and settings are independent per pane.

| Option | Exact implemented observation |
| --- | --- |
| Swing levels | High/low with 2, 3, 5 or 10 bars on each side. Confirmation happens after the right-side bars close. An equal adjacent extreme selects the last candle of the plateau. |
| Break / BOS | Close beyond a confirmed swing by more than half a tick. The first directional break is labelled `Break`; a subsequent break in the existing break direction is `BOS`. Each swing can break once. |
| CHoCH / MSS | A close break against that direction is `CHoCH`. It becomes `MSS` only with displacement: body ≥60% of candle range and range ≥1.5× prior mean true range over up to 14 bars, requiring at least 10 prior contiguous bars. |
| Liquidity sweeps | Wick through a confirmed swing followed by a close back on its original side. One sweep annotation per swing. BSL/SSL name the price observation, not observed stop orders. |
| EQH / EQL | Successive confirmed swing highs/lows within two instrument ticks. |
| FVG | A three-candle high/low gap, known after the third candle closes. It is marked touched on entry and retired after a complete traversal. |
| OB proxy | Last opposite-colour candle in the previous 20 contiguous bars before a confirmed structure break; its entire high/low range is used. It appears from the break confirmation and invalidates on an opposite close beyond its boundary. |
| Breaker proxy | An invalidated OB proxy becomes an opposite-side zone at the invalidating close. It retains the explicit proxy label. |
| Premium / discount | Latest confirmed swing-high/low range and its 50% equilibrium. |

The implementation reads at most 2,000 loaded chart candles. Missing or partial historical intervals reset structural state; it does not bridge missing prices. Forming candles cannot confirm labels. Replay uses only its revealed bars. Historical event records retain their original confirmation time when later candles are appended. Provider corrections, a different loaded history window or a change in settings can change a recalculation; this is not a server-side immutable signal journal.

These are explicit price-action definitions. They do not establish institutional intent, calibrated probability or a profitable trading edge. Existing A–B methodology and chart-zone layers remain separate; enabling overlapping FVG layers can show both definitions.

Definition background: [LuxAlgo market-structure documentation](https://docs.luxalgo.com/platform/algos/price-action-concepts/market-structures), [MSS variations](https://www.luxalgo.com/blog/market-structure-shifts-mss-in-ict-trading/), and [TradingView's explanation of pivot confirmation and hindsight plotting](https://www.tradingview.com/pine-script-docs/concepts/repainting/). Detection and rendering here are original local code, not an imported indicator.

## System checks and current gaps

### Availability — highest priority

At the first process/listener check there was **no listener on port 8765** and no running Candlex app/supervisor. The old status JSON still claimed running; it was stale. Started the existing protected pilot, without changing its domain or access configuration. Cold archive reconstruction took approximately **five minutes** on this run.

After startup:

- App PID **22772**, supervisor **4676**; pilot reported running, capture active and zero retry attempts.
- Local login returned HTTP 200 in approximately 63 ms.
- A normal isolated Chrome visit to **https://app.candlex.world/login** returned HTTP 200 and the login form.
- An unauthenticated local `/api/health` returned 401, as expected. The authenticated chart itself was not tested using a client account.
- Direct Python public probes received Cloudflare 1010 while Chrome loaded successfully. This is a probe/client difference; Cloudflare security settings were not weakened.
- Both BTC and PAXG resumed receiving confirmed candles through **20:15 IST**. The journal also shows a several-minute REST transport interruption and subsequent candle backfill. Recovery is working, but uninterrupted provider delivery is not established.

**Next work:** versioned projection checkpoints with deterministic replay verification; a startup/readiness page; a fresh status heartbeat so a dead process cannot appear running; separate service, network, venue and stale-market health. An always-on host would remove laptop sleep/restart dependence, but would not by itself fix the software bottlenecks.

### Responsiveness — highest priority

Current application logs include heartbeat stalls of approximately **2–3 seconds**, including a captured stack in `Runtime.consume → Runtime.accept → Store.ingest → Store.save_features`. Older logs also contain longer stalls. The code performs synchronous SQLite writes/feature commits on the event loop. Separately, repeated market HTTP transport failures were logged at **20:11–20:13 IST**, followed by catch-up at **20:14–20:15 IST**. These are distinct local and network failure modes; a new chart design cannot fix them.

**Next work:** a single bounded journal writer with ordered acknowledgements and crash-safe recovery; keep lightweight quote/health delivery independent of expensive history/model work; measure p50/p95 response time and loop delay under a four-chart workload. Preserve event receipt order, correction identities and repair semantics during that change. Multiplex identical pane subscriptions and pause unnecessary work for hidden panes.

### Storage and memory — high priority

Measured main journal: **18.26 GiB**, WAL **0.28 GiB**; research journal **0.21 GiB**. These are individual files, not the whole project size. Drive D had approximately **23.08 GiB free**. Available RAM varied around **0.7 GiB** on a machine reporting **7.35 GiB usable physical RAM**.

Lossless raw compression, backup retention and storage telemetry already exist. They do not cap indefinite capture-history growth.

**Next work:** verify a backup, then design time-partitioned cold archives with transparent reads and a disk budget. Keep candle, footprint and replay history available. Avoid a live VACUUM or ad hoc raw-history deletion. Keep model training isolated and memory-capped. The new structure overlays are bounded and do not copy the market archive into the browser.

### Forecasting and decision quality — high priority

Reliable next-candle direction and a reliable exact price path remain **unestablished**. The latest activity/adaptation experiment recorded 46.94% versus 45.25% on 1,894 matched native PAXG cases, but failed the full replacement checks. It was not deployed. This UI work does not improve those accuracy numbers.

**Next work:** a causal feature/target pipeline with immutable issue records, per-asset/per-horizon calibration, independent validation windows, transaction-cost-aware decision evaluation and explicit abstention. Preserve separate labels for the forming candle, unopened next candle and multi-bar end direction. Evaluate new structure observations as candidate features offline before granting them any forecasting or paper-entry authority. Do not combine correlated timeframes by counting votes as an independent probability.

### Data completeness and chart parity — next priority

Historical venue candle totals do not recover missing aggressive-buy/sell executions or footprint price cells. The new Inspector preserves the distinction between unavailable flow and zero flow.

**Next work:** a coverage map for candles, executions and depth; gap alarms and permitted historical trade backfill. Refactor replay, MTL and depth controllers into pane-owned instances for full simultaneous parity. Extend the pane Inspector's candle audit beyond its current OHLC/activity summary. Add tests with realistic session calendars and provider corrections, not only visual fixtures.

## Verification

- **71 JavaScript tests pass**, including causal structure confirmation, gap resets, plateau handling, FVG retirement, OB/breaker transitions, pane-local actions, frozen projection windows, request cancellation, existing replay isolation and existing chart/forecast controls.
- Isolated Chrome rendered the actual HTML/CSS/chart modules against synthetic market fixtures: single chart, two charts, four charts at 1440 × 900, and stacked mobile at 680 × 900. No page errors or horizontal overflow. Screenshots are in `artifacts/chart-workspace-20261028/` and are **synthetic previews**, not live market evidence.
- Header toggle, history popup, secondary Display/structure controls and chart resizing were inspected visually. Four-pane companion canvases measured about 664 × 298 px in that fixture.
- Live service/login and bounded journal checks were separate from synthetic visual tests. No authenticated end-to-end order/alert creation or real trade was performed.

Reload Candlex with **Ctrl+Shift+R** to load workspace asset version **56**. Start with Display → SMC / ICT → Structure, then enable additional layers as needed.
