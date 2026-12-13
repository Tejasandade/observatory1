# Chart workspace - pilot 0.19

The chart is the primary workspace. The inspector, drawing properties, display options open only when needed. Context, independent entry assistance, client theses and paper history remain below the chart.

Delta PAXG is the default chart for this pilot. Its traded volume, trade receipts and displayed depth are venue-specific evidence. XM remains a separate broker CFD price reference; changing the default chart does not change research eligibility or enable paper trading.

## What the trader can use

- + Charts: choose one, two, three or four simultaneous panes. Drag the column/row divider to resize; double-click it to reset equal sizes. Full view on any pane maximizes it; Restore or Escape returns to the layout. Each has an independent symbol, interval, zoom, activity mode and live subscription. Make main swaps a companion into the drawing/inspector role. Closing a pane aborts its subscriptions. Layouts and size ratios are saved in this browser. The inspector is a viewport drawer with its own metrics scroll and close button.
- Price-axis timer: next to the forming candle's price. It disappears when forming-price updates pause or expire. Fresh trade updates may keep the price timer active while the separately labelled REST activity snapshot is older. The redundant header timer and Feed button are removed. Tick charts show receipts remaining.
- Lines: horizontal, vertical, trend, arrow, parallel channel and a close-price regression channel with two residual standard deviations. Regression describes the selected historical fit; it is not a prediction interval.
- Notes: text, price note, multi-point path (Enter to finish), and a three-point quadratic curve (start, control point, end).
- Existing tools: rectangle, A-B MTL, Fib, configurable-unit ruler, independently editable long/short R:R plans.
- Persistent price/date range measurements and fixed/anchored activity profiles.
- Drawing interactions: click to select, drag to move, drag handles to resize, double-click for properties, Delete to archive. Weak magnet snaps to nearby OHLC within 12 pixels; strong magnet selects the closest OHLC of the nearest candle. Text, font, colour, line style/width and profile bin count are editable.
- Individual saved lock/hide and browser-wide lock/hide toggles. The drawing list restores hidden objects. Deleting a drawing preserves its append-only audit trail.
- Optional 90% body markers exactly use abs(close-open)/(high-low) >= 0.9, require non-zero range and directional body, and run on closed candles. A marker describes candle geometry; it does not establish predictive value.
- Volume-width candles and candle activity bubbles. Width uses square-root activity relative to the visible-window mean, clipped to the available bar slot; bubble radius uses the same square-root ratio. These visual scales are display conventions. Colours follow candle direction, not aggressor side.
- Quote price-crossing alerts: bid, ask or midpoint; up/down/either direction; one-shot, persistent, cancellable. Only fresh observed crossings after creation trigger. Gaps and restarts reset the baseline. Alerts continue while the server and collector run; visual delivery requires a signed-in open browser. No orders, external messages or historical inferred triggers.

## Volume labels matter

Delta PAXG/BTC reported candle volume is venue contracts. XM GOLD.i# activity is broker tick volume (quote update count), not traded gold volume.

Estimated candle pressure splits reported activity by (close-low)/(high-low); the remaining fraction is down pressure. A zero-range bar splits equally. Paired green/red positive bars distinguish the two estimates and sum to reported activity. Hover shows both numbers, total and SMA 20 when 20 observations exist. They are **not measured buy and sell quantities**.

Fixed/anchored profiles uniformly allocate each loaded closed bar's activity across its high-low range. The largest estimated bin is highlighted. Profiles use only loaded bars, omit unavailable activity, and remain explicitly estimated; tick-based profiles are called tick activity. They are not actual executed volume at price.

Captured Delta aggressive buy/sell mode measures websocket receipts only, using the documented buyer role (t = aggressive buy; m = aggressive sell). Unknown side stays separate. REST samples are excluded. These quantities do not replace provider candle volume. Coverage is always **unverified**: identical unsequenced prints may be separate executions or duplicate delivery, and restart/stream gaps are recorded.

Display > Chart style > Captured Delta footprint shows aggressive sell x buy at price bins; zoom in for numeric cells. Delta above a bar is captured buy minus sell. The renderer can merge adjacent price bins for legibility, preserving quantities. These are not resting DOM orders. New receipt history begins with collection in this release; each query is bounded to 50,000 receipts and 600 bars. Clipped buckets and truncation are disclosed. XM has no verified executed trade tape.

The [reference Octopu$ indicator](https://www.tradingview.com/script/wgoAmekR-Volume-BUYxSELL-Pressure-by-Octopu/) is protected source. Its author describes buy/sell pressure and an average line; we label our formula and do not claim an exact clone or actual aggressor classification from candle geometry.

## History and intervals

The chooser groups 1/10/100/1000 received-trade ticks; 1/5/10/15/30/45 seconds; common minutes/hours; daily, weekly and calendar intervals. Legacy extra minute/hour API views remain available for existing drawings.

Second charts group receipts by event time without inventing empty bars. Tick groups use persistent instrument-local receipt ordinals. Tied/backward times get a minimally adjusted monotonic chart axis; original market and receipt timestamps are retained. Closed buckets do not mean a complete tape. These chart views never enter native quantitative features; analysis below uses confirmed 1m candles while a captured interval is selected. No seconds/ticks are synthesized from XM sampled quotes.

Scroll near the left edge or choose Older candles. Date navigation requests a page around the selected UTC time. XM pages come through the existing read-only local collector. Delta pages can download supported public native candles into the separate research archive. Tiingo reads saved history and does not bypass its provider request budget.

At most 10,000 candles are retained in a browser window. Scroll-left paging continues while the viewport needs more history; at the cap it switches to an earlier window. Date navigation can jump directly to an old period. Latest restores the current window. Neither operation deletes the disk archive. Higher intervals automatically request native history on selection. Weekly/monthly/yearly chart summaries read up to 2,000 coarse inputs; partial listing periods and session gaps are labelled, never filled. Developing calendar summaries stay visible. Strict confirmed research projections remain unchanged and may still be warming up.

Footprint mode retains ordinary price candles when zoomed out or outside the receipt archive. Zooming in reveals measured captured cells where available. Loading older native history also requests earlier stored footprint buckets. Choosing Footprint selects captured buy/sell activity; the user can explicitly switch back to pressure estimates. Grouped rows preserve quantities, include unknown-side totals separately and disclose unverified capture. See [verified history coverage](HISTORY_COVERAGE.md).

## Practical workflow

1. Pick the correct market and interval. Use the symbol label, coverage notices and Data health when source identity or freshness is uncertain.
2. Keep the main chart clear. Open Display to add the activity pane, EMAs, 90% markers or bubbles only when needed.
3. Draw and annotate a thesis; use magnets and exact properties to refine it. A manual plan's R:R is before costs.
4. Use measured context and the independent entry assistant below the chart. A geometrical pattern or volume estimate alone is not an entry signal.
5. Right-click an empty chart spot or open Alerts, then choose price, bid/ask/midpoint and crossing direction. A new fresh quote establishes the baseline; a later crossing triggers once. Set a quote alert for a price you want to watch. It is a notification, not an instruction to enter.

References: [Delta API](https://docs.delta.exchange/), [MetaQuotes tick retrieval](https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py), [Lightweight Charts axis primitives](https://tradingview.github.io/lightweight-charts/docs/5.1/api/interfaces/ISeriesPrimitiveAxisView). Checked 6 October 2026. Implementation uses the bundled Lightweight Charts 5.0.8 and retains attribution.
