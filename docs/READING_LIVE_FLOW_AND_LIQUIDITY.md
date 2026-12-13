# Reading live footprints and resting liquidity

## Footprints: executions we received

The left/red number is aggressive selling; the right/green number is aggressive
buying, in Delta contracts. Delta publishes the buyer's maker/taker role: a taker
buyer is classified as buy aggression and a maker buyer as sell aggression.
Delta above a candle is captured buy minus captured sell. Unknown sides remain
separate. Prices are grouped into rows for readability; those rows are not always
one exchange price tick. Row quantities still sum to the captured totals.

The dotted line and live price label use the forming candle’s colour: green when
close is at/above open, red when below open. They match the candle timer. The header separately
shows last trade and bid/ask; those values can differ. A candle price line does
not mean every execution at that price was captured.

Open **Trade capture · details** for last receipt age, known collection gaps and
partial intervals. The old yellow strip has been removed. Coverage remains
unverified because this trade stream does not prove an uninterrupted sequence
of all exchange executions. Sleep, outages and collector restarts leave missing
trades. Earlier versions showed fewer quality labels, not more complete data.

Native live footprints seed a recent history view, then refresh a small tail
every 750ms after the previous main-chart response. This is a polling cadence,
not a delivery guarantee. Network delay and low trade activity affect visible
changes. Companion charts refresh on live messages with a 750ms minimum spacing.
Time-based footprints, including custom hours, days, weeks and calendar months,
aggregate all saved executions in each requested interval. They no longer clip
the calculation to the latest 50,000 receipts. Tick charts retain their original
receipt ordinals.

The older normalized event journal contained 70,160 PAXG executions absent from
the newer footprint receipt table. These are now recovered into an indexed chart
cache, deduplicated by event identity. The combined recording begins October 3,
2026 at 10:05:51 UTC. In the recovery check it provided 22 four-hour intervals
and five daily intervals. These counts describe saved intervals, not complete
coverage of every trade.

Intervals with no saved executions retain ordinary filled candles. Inside a
footprint, **—** identifies an unobserved price row; it is not a verified zero.
An observed row can legitimately have zero on one aggressor side. Downloaded
OHLC history cannot supply the missing price-by-price aggressor executions.
Delta’s public trade endpoint supplies recent trades, without documented
arbitrary historical pagination: [Delta public trades](https://docs.delta.exchange/#get-public-trades).

## Heatmap: displayed resting orders

Turn it on through **Display → Delta liquidity heatmap**. The overlay now sits
behind candles. Open **How to read resting liquidity** in Display for a table of
the largest current bid and ask price levels and their contract quantities.

| What you see | Meaning |
| --- | --- |
| Left → right | Observation time |
| Bottom → top | Price |
| Blue | Smaller displayed order size |
| Amber | Larger displayed order size |
| Pale | Size at/above the visible-window 95th percentile |
| Bid / buy in the table | Resting buy orders |
| Ask / sell in the table | Resting sell orders |

Colour now means **quantity**, not side. The visible-window colour ceiling is
shown in contracts. It changes when the visible window changes, so equal colours
in different chart windows need not mean equal quantities. Minimum contracts
filters small levels; opacity controls contrast. The separate 10-minute view is
optional and off by default. Its scale is its own price/time scale.

A horizontal band means that price was repeatedly observed with resting size.
It does not establish that the same individual orders remained there. If the
band disappears, the snapshot alone cannot distinguish a fill, cancellation,
movement outside the sampled depth, or missing collection.

Use a band as a place to observe a reaction: compare price approaching that level
with received execution flow and subsequent price behavior. A bright band is
not an entry, a guaranteed support/resistance level, or a reversal prediction.

## Recorded full depth and its limits

The recorder now uses Delta's public `ob_updates` full-book stream independently
of the trade stream and browser checkbox. It reconstructs the snapshot and each
incremental update, checks consecutive sequence numbers and the provider's CRC32
checksum, and resubscribes on a failed check. A fresh checked book takes priority
over the shallower REST fallback. Live book observations publish about once per
second; a compressed checked state is saved about every five seconds. Every
100ms incremental message is checked but is not retained as a replay event.

Live browser payloads include levels within 2% of the midpoint to bound transfer
cost; the server retains the full received state. Historical chart requests filter
levels to the requested price window and sample time buckets. Earlier recordings
retain their top-15/REST coverage and cannot become full depth retroactively.

Enable **Mark large persistent visible levels** in Display to see up to six
nearby bid/ask markers. They rank current levels within 1% of the midpoint using
size × (0.5 + 0.5 × observed persistence) over the last minute. **Seen n/m** counts
comparable saved observations with that price present; it does not prove the
same order existed uninterrupted. **Net size change** compares displayed quantity
at the first comparable observation with the current quantity. It cannot separate
new orders, cancellations and executions. This is a descriptive ranking, not a
validated trading signal.

Saved snapshots load independently of whether this browser checkbox was on.
Only periods actually recorded are available. Historical OHLC downloads contain
prices and total volume, not the old order book or historical buy/sell executions.
Each sample is held for at most five seconds, and gaps stay empty. When zoomed
out, a sample has a one-pixel rendering minimum, not guaranteed continuous depth.

Neither the public book nor this display reveals other traders' hidden stop-loss
orders. A laptop sleep, power outage or internet loss still stops collection.
Tunnel-only recovery now rotates public access while retaining the running app
and collectors; it does not recover data lost while the laptop was offline.
Stored book states consume disk space, which must be monitored alongside the
existing candle/trade archive.

Primary references:
- [Delta websocket trades and depth](https://docs.delta.exchange/#trades)
- [Delta full-book updates, sequences and checksum](https://docs.delta.exchange/#ob_updates)
- [Bookmap heatmap conventions](https://bookmap.com/knowledgebase/docs/KB-SettingUpAndOperating-HeatmapMainChart)

## Earlier footprint recovery verification

- Regression suite: 215 tests passed. Recovery tests cover identity deduplication,
  redelivery, calendar boundaries and preservation of tick groups.
- Flow calculations conserve received buy/sell/unknown quantities.
- Local read-only recovery benchmark: 70,160 older PAXG executions indexed in
  memory; 1m/4-interval tail about 9ms, 4h/120-interval seed about 1,250ms,
  daily seed about 572ms. Calendar/week/custom-hour row totals conserved. These
  are computation measurements, not promised browser/network latency.
- Node checks cover filtered quantities, saved history, freshness/isolation,
  footprint row totals and a dotted line drawn above the footprint cells.
- Protected public browser check at 3440px: no horizontal overflow or JavaScript
  errors, green and red candle-coloured price lines verified, details collapsed, live receipts advanced,
  received quantities conserved, and the heatmap rendered behind candles. One
  public tail response measured 227ms including transfer, with receipts about
  3.4 seconds old. Public history requests returned 22 four-hour, five daily,
  42 two-hour, two weekly and one monthly captured interval, with no quantity
  conservation error. Weekly/monthly counts reflect only the recorded days. The enabled client grant was checked without signing in as
  the client or replacing their session.
