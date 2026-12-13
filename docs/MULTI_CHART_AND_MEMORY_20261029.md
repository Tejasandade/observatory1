# Multi-chart workspace and memory inspection — 29 October 2026

## What changed

The Observatory's existing colours, typography and terminal controls are retained. Multi-chart mode now gives each pane a 25-pixel identity strip and shows a single shared control row for the selected chart. Select a pane by clicking it, its caption, or its tab. Only that pane shows its drawing rail. The original controls and event handlers remain inside their own chart's DOM, so selecting another chart cannot silently change the market used by an alert, level, drawing or entry action.

Choose **Tiles** to watch charts together, or **Tabs · full chart** to use one full-size canvas while retaining the other charts and their settings. Screens at or below 800 pixels use the full-size tab view automatically. Expand a pane with its corner button; Escape restores the grid. Alt+1 through Alt+4 select charts; the tab buttons also support Left/Right arrows. Existing splitters, intervals, Display settings, history, inspector, forecasts and workbench promotion remain available. Advanced tools that previously required the main workbench still use that path.

Layout changes preserve the visible time span. Activity pane height and labels settle after the chart library resizes, including when a hidden tab becomes visible. The duplicate floating Show header control is hidden while the workspace's own header toggle is in view.

## Memory work inside Candlex

- Hidden companion charts keep incoming state and quotes, while deferring canvas/indicator rebuilds and supplemental flow reads. They catch up when selected. Closing a chart still releases its subscription, controllers and chart resources.
- Main and companion forecast UI polling pauses while their canvas is hidden in full-size tab or expanded-pane views. Selecting the chart requests fresh data. This changes UI polling, not model probabilities, model acceptance criteria or server market-data collection.
- Disabled heatmaps release their historical/raster caches and retain only 12 recent live book samples as a warm cache, rather than up to 600. A separate enabled consumer of the same market can retain its larger cache. All cached merged lists are invalidated on trimming so they cannot keep the discarded books alive. This is a 98% reduction in retained warm-cache sample count when the last heatmap consumer is disabled; it is not a claim of 98% lower total application RAM.
- The server's recorded depth and trade archives are preserved. Enabling the heatmap can hydrate recorded history again. Native live feeds and server-side alert/market-data processing continue.

## Laptop findings

Read-only inspection at 16:42 UTC found an 8 GB DDR4-3200 module in a Victus by HP Laptop 16-e0xxx. Windows reports 7,522 MB usable, with 650 MB available. Its reported kernel boot time was 28 October at 11:24 IST, so these are not measurements immediately after a clean restart.

| Measurement | Initial check | Follow-up about 22 minutes later |
|---|---:|---:|
| Available physical memory | 650 MB | 665 MB |
| Nonpaged kernel pool | 1,353 MB | 1,368 MB |
| Paged pool allocation | 881 MB | 897 MB |
| Committed memory | 17,922 MB | 17,936 MB |

The page file was allocated about 14 GB, with 1,884 MB in use at the first check. Committed bytes, paged pool allocations and process private bytes are not all resident physical RAM. Process working sets can include shared pages, so summing them does not reproduce Windows' physical-memory total.

The largest application groups included Chrome, ChatGPT, WebView2 and Python. Windows also showed approximately 936 MB in the Memory Compression process. These figures indicate system-wide pressure, not a finding that Candlex alone consumes the laptop's RAM. Two kernel-pool readings cannot prove a driver leak or identify a responsible driver. Microsoft's guidance calls for longer observation before diagnosing a leak: [Performance Monitor memory investigation](https://learn.microsoft.com/en-us/windows-hardware/drivers/debugger/determining-whether-a-leak-exists).

## Practical next steps for Windows

1. Review Task Manager → Startup apps or Settings → Apps → Startup. Registered entries include Epic Games Launcher, Riot Client, TeraBox, Teams, Docker Desktop and Adobe synchronizers. The registration inventory does **not** establish that every entry is currently enabled. Disable optional entries you do not need at login; retain the applications and synchronization you use. [Microsoft startup guidance](https://support.microsoft.com/en-us/windows/experience/startup-boot/configure-startup-applications-in-windows).
2. Use Chrome Settings → Performance → Memory Saver, with Candlex in the **Always keep these sites active** list. This allows unrelated inactive tabs to release memory while avoiding deactivation of the live chart. [Google performance settings](https://support.google.com/chrome/answer/12929150?hl=en).
3. At a convenient maintenance time, collect a baseline after a Windows restart before restoring the full browser/app session, then open the usual apps and compare. This is needed to investigate the reported 90% immediately after restart. No restart or Windows startup configuration was performed during this work.
4. For hardware headroom, the HP guide for this model family lists two memory sockets and supported 16 GB and 32 GB configurations using DDR4-3200. Windows currently detects one 8 GB module. A compatible second 8 GB module would bring the laptop to 16 GB; confirm the exact product and module compatibility before purchase. [HP maintenance guide, product specifications](https://h10032.www1.hp.com/ctg/Manual/c07595967.pdf).

## Validation and recovery

- JavaScript tests cover retained control identity, selected-chart ownership, hidden incoming candles, polling pause/resume, cache release, unique chart identities, closing subscriptions, replay isolation and original forecast behaviour.
- Chrome checks use isolated synthetic data with no account/trading writes. Single, two-, three- and four-chart layouts, full-size tabs, mobile, popup positioning and visible-time preservation were checked. In the tab check exactly one pane was visible, hidden forecast requests were zero, and selecting that pane resumed its request. Price/activity row heights were about 592/111 pixels in the full-size companion view.
- Evidence: `artifacts/multi-chart-20261029/render-check.json`, `tests.tap`, preview PNGs, `memory-followup.json`, and `artifacts/memory-inspection-20261029.json`.
- Source-only rollback snapshot: `backups/observatory-20261029T164536599580Z/source.zip` (verified, 451 source files). No model promotion, archive deletion, Windows process termination or service restart was performed.

These are functional and bounded-cache checks, not a long-duration memory soak test or a measurement of savings in the user's existing Chrome session. The updated browser code takes effect after a page refresh.
