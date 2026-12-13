# Live market display and trader workflow — 0.9

The trader gets measured context, visual planning and an auditable research
dataset. No predictive edge has been established; BTC paper generation remains
disabled. Existing gold paper plans are experimental, with no broker orders.

## Price display

The reported screenshot showed TradingView 85,287.5, our bid 85,287.50, and our
last closed candle 85,294.50. The principal demonstrated discrepancy was comparing
a forming candle to a completed candle. Other differences require matching the
exact venue, contract, price basis and interval. Delta India BTCUSD is retained;
moving to another exchange does not repair a local closed-only display.

The chart now adds a **FORMING** preview seeded by Delta's REST traded-price OHLC,
using its explicit interval start. Subsequent received public trade prints preview
high/low/close. The current OHLC snapshot is reconciled approximately every two
seconds while a view has a recent local SSE subscriber. Network/request time adds
latency; delivery and coverage are not guaranteed. Unsequenced trade receipts
are not summed into volume. Forming volume remains the provider REST snapshot,
and derived views sum available constituent candle volumes.

At rollover, a finished preview is not promoted by the local clock. It disappears
until the provider confirms the completed bar or supplies the new forming one.
Research finalization retains a five-second close grace period. Native capture
continues without the browser. Fast views share one request per instrument/native
base frame and expire after 20 seconds without SSE interest. Provider errors obey
retry delays. A stale preview expires after 90 seconds or at interval end.

The toolbar distinguishes **Last trade**, **Bid/Ask**, and **Closes in**. A last
trade can differ from either side of the book. Hover OHLC/volume works with activity
bars hidden; zero volume is shown as zero, missing volume as unavailable. A forming
bar is identified as a preview and its volume as a snapshot. EMAs, flags, current
chart FVG/origin zones, MTL and inspector statistics still use completed bars.

Countdown uses server UTC; its tooltip shows the UTC and browser-local close time.
Changing the time-zone display does not change candle epochs. Provider trade
timestamps more than one second ahead of receipt produce a visible clock notice.
Do not silently subtract that discrepancy or equate a clamped quote age to measured
zero network latency. Source clocks and local Windows time need independent checks.

## What the measurements help assess

| Measurement | Definition | Practical use | Limit |
|---|---|---|---|
| OHLC, body/range, wicks, close location | Completed candle geometry | See a close outside a reference range or a push that closes back inside | No proof of institutional intent or the next direction |
| Prior ATR14 and range / prior ATR | Mean true range from 14 transitions ending before the inspected candle | Compare planned entry/stop distance with recent movement; identify unusually large bars | Not a recommended stop, daily volatility forecast or edge |
| Efficiency20 | Absolute net movement divided by the sum of absolute close-to-close moves over 20 transitions | Separate a relatively directional path from a choppy path | Describes the past; state threshold 0.4 is an unvalidated interpretation |
| Momentum20 | Log return across 20 transitions, in basis points | See the direction and scale of recent price change | No continuation probability |
| Realized volatility20 | Square root of summed squared log returns over 20 transitions, in basis points | Compare recent movement across horizons and regimes | Not annualized; horizons have different durations |
| Relative venue volume20 | Candle volume / mean volume of 20 previous contiguous candles | Compare participation with this venue's recent baseline | No whole-market volume, directional intent or seasonal adjustment |
| Open interest and change | Provider OI close and close-minus-open for the interval | See outstanding-position participation alongside price/activity | Raw provider units, each position has counterparties; direction cannot be inferred |
| Rolling bar-weighted-price proxy | 20-bar typical price weighted by bar volume | Descriptive reference for recent traded activity | Not a trade-level VWAP or execution benchmark |
| Displayed depth and top-five imbalance | Available venue book snapshot and bid/ask size imbalance | Review displayed liquidity and current spread | Orders can cancel; no verified spoofing/hidden-liquidity detector |
| Trade receipts / REST sample | Provider trade prints with role-derived aggressor labels | See recent visible activity on this venue | Unsequenced, incomplete; no reliable cumulative delta |
| Multi-horizon states | The same completed-bar measurements on scalp/intraday/swing resolutions | See whether recent paths align or conflict across horizons | Timeframe alignment does not establish a signal |
| FVG/C1/C2 and origin-candle zones | Client's measurable MTL rules; OB labelled as a proxy | Organize visual methodology, identify zone tests, plan a manual trade | No empirically demonstrated edge; OB proxy is not a verified client OB rule |
| Health and provenance | Market, receipt, availability times; versions; raw journal | Identify stale data and reproduce what was known for research | No feed completeness guarantee |

The new **What to watch now** panel explains price path, movement size,
participation and execution conditions for the selected market/timeframe. Its
rolling last-20-closed-bar high/low is a reference for the next close, not an entry
recommendation. It follows live latest closed bars even when an older candle is
inspected. Gaps/stale measurements suppress context instead of inventing values.

## Example workflow

1. Confirm the selected venue, contract, quote freshness and forming/closed status.
2. Mark the client's relevant levels or inspect an A–B leg; these add context and
   do not initiate the independent market capture.
3. At a range boundary, compare the confirmed close, path efficiency, candle range,
   venue volume and available participation. A wick beyond and close back inside
   is measurable rejection, not proof that a stop hunt occurred.
4. Use the Long/Short plan to set entry, invalidation and target. Compare stop
   distance with ATR and spread. R:R is geometric before fees/slippage; account
   cash risk and sizing are not implemented.
5. Check other horizons and whether the actual MT5 execution feed agrees. PAXG
   is tokenized gold and its weekend activity does not mean MT5 gold is trading.
6. Save the observation/plan for review. The independent journal and paper research
   provide material for later historical, walk-forward and out-of-sample tests.

## Next priority

Use a read-only feed from the client's current MT5 execution account, separate
from the firm/broker profile. This resolves execution-price, symbol-size and session
differences. Then add measured alerts and risk sizing with actual contract/account
rules. Test hypotheses per market and horizon with realistic costs, temporal
validation and robustness checks before enabling validated entry recommendations.
Neither “perfect entry” nor trap protection can be promised from the current data.

Primary adapter reference: https://docs.delta.exchange/ . The documented public WS
candlestick example supplies a publish timestamp but no explicit candle interval
start; it is not used to finalize the research OHLC. REST interval starts and the
separate trade/book timestamps are retained as delivered.
