# Swing confirmation, history and liquidity — 29 October 2026

## Reading swing confirmation

A swing high is an extreme relative to N candles on its left and N on its right; a swing low is the corresponding low. The pivot candle makes the total window 2N+1 candles. Right-side candles must close before the swing is confirmed. A larger setting filters smaller swings and delays recognition; it does not establish a more accurate forecast.

| Setting | Candles in the window | Delay after pivot close on a 5m chart |
|---|---:|---:|
| 2 each side | 5 | 10 minutes |
| 3 each side | 7 | 15 minutes |
| 5 each side | 11 | 25 minutes |
| 10 each side | 21 | 50 minutes |

The chart now explains the delay for its own interval. Received-trade bars and calendar-month bars state that elapsed time varies. Equal extremes choose the last candle of a plateau. Swing annotations begin at confirmation rather than pretending they were available at the pivot.

## Browsing past observations

The old maximum of 60 was a drawing limit, not a limit of 60 candles. Previously the calculation also discarded all but the latest 240 events and 120 zones/pivots, making much older loaded history inaccessible.

Display → SMC / ICT now provides:

- 15, 30, 60, 120 or 240 annotations per visible event/zone layer.
- Older structure / Newer structure buttons which preserve the chart's approximate zoom.
- A shortcut to History for loading older candles or jumping to a date.
- Historical zones, including their filled or invalidated portions. Disable this switch to see zones still open at the last visible close.
- A status count for loaded bars, visible closed bars and candidate annotations.

Calculation retains the latest 10,000 loaded candles in the current browser window. Pan left or load another historical window; this is not an unlimited scan of the archive. No candles or source records are deleted by these display limits. Main and secondary charts share these structure controls with independent settings and navigation.

Historical zone fills, inferred liquidity and the dealing range are evaluated at the last visible closed candle. Future fills or trades through a swing do not erase its earlier appearance. Replay remains limited to revealed closed candles. Missing/incomplete intervals interrupt continuity, rather than carrying old pools through an unknown gap. Active zone tracking is bounded at 240; an evicted zone is labelled `tracking limit`, not falsely marked filled.

## Two different liquidity views

**Display → SMC / ICT → Liquidity:** confirmed, untaken swing highs and lows above/below the last visible close. BSL and SSL are inferred locations, not observed stop orders. Equal highs/lows within two ticks are grouped. Up to three nearest visible groups per side are drawn to keep the chart readable. A subsequent completed candle trading beyond a level retires that inferred pool. Sweeps require a wick beyond the latest structure pivot and a close back inside; a trade through a pool is not evidence that actual stops executed.

**Display → Liquidity · recorded resting orders:** exchange bid/ask limit quantities recorded by the existing depth collector. Blue, amber and pale colours represent increasing displayed size. Optional current markers show large bid/ask orders observed at least three times and present in at least 70% of the covered observations. This is distinct from executed buy/sell volume and hidden liquidity.

Current resting-order markers and the separate current-depth inset are hidden when the chart is panned into an older time window, even if the chart has not entered pinned-history mode. Missing recorded depth remains empty. Historical candles cannot reconstruct a past order book. Books with stale or implausibly future event/receipt clocks do not qualify as current. History requests now have a 12-second deadline, cancellation and retry handling, so a hung request cannot permanently block later depth history.

## Inspection and validation

- All chart JavaScript checks pass, including historical prefix consistency, delayed swing confirmation, gaps, 10,000-bar bounds, visible-window limits, depth freshness and cancellation.
- Isolated Chrome rendering uses synthetic data and makes no account or trading writes. Main-chart older-structure navigation and the History shortcut work. Single, two-chart, four-chart and mobile layouts have no JavaScript errors or horizontal overflow; lower-pane popups stay within the viewport.
- Evidence: `artifacts/structure-liquidity-20261029/render-check.json`, PNG previews, `tests.tap` and `system-health.json`.
- Live service remained PID 20800. At 15:41 UTC, local status was ready with processing age 0.06 seconds; public login returned HTTP 200. No service restart was required.
- At that check, free RAM was 377 MB of 7,522 MB, and D: had 22.05 GB free. These are point-in-time readings, not a long-running load test.

## Remaining priorities

1. Memory pressure and uninterrupted hosting/recording. A healthy check now does not remove the laptop's sleep/restart dependency or prove that every client session stays connected.
2. Historical execution/depth coverage. More candles alone cannot restore missing footprint, aggressor-side or order-book data. Coverage must remain explicit during replay and model training.
3. Forecast evidence. Structure and liquidity are context observations. These UI changes do not establish reliable next-candle direction or a reliable future path. Existing model acceptance criteria and frozen research plans were not changed.

Source-only rollback snapshot: `backups/observatory-20261029T152235240943Z/source.zip`. No live orders, model promotion, source data deletion or restart was performed for this change.
