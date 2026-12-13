# Candle volume, FVGs and liquidity: October 7, 2026

## The reported 6:42 PM IST PAXGUSD candle

This is the one-minute candle starting October 7 at 13:12 UTC. The saved closed
provider observation and a fresh read of Delta's public candle endpoint agree:

| Field | Value |
| --- | ---: |
| Open | 4,102.46 |
| High | 4,105.10 |
| Low | 4,101.80 |
| Close | 4,102.00 |
| Provider total volume | 3,911,791 contracts |

The screenshot was using **Candle pressure · estimate**. It assigned volume from
the close's position inside the high–low range:

Buy estimate = 3,911,791 × (4,102.00 − 4,101.80) / (4,105.10 − 4,101.80)
= **237,078.24**. Sell estimate = total − buy estimate = **3,674,712.76**.

The close was near the low, so the formula assigned about 94% to selling. This
does not prove that 3.67 million contracts were aggressively sold. Every execution
has a buyer and seller; the measured split classifies which side initiated it.
OHLC cannot identify that initiator.

Delta charts now default to **Total volume + captured buy / sell**. The background
bar is provider total volume. Red/green paired bars use received aggressor trades
only. Their total is a separate sample and is not added to provider total volume.
A missing split remains unavailable; it is not zero or an invented estimate.
The estimate remains an explicitly labelled optional mode.

## Can displayed volume change?

Forming candle volume and its pressure estimate change as trades arrive and
high, low and close move. Received trade splits can grow when additional delayed
or recovered receipts become available. Closed provider OHLC/volume can also be
corrected by the provider; corrections are retained in the journal.

For this particular candle, the checked live/research/cache sources contained
**one distinct closed OHLC/volume value**. The current public endpoint returned
the same value. There is no evidence in those records of a changed closed volume;
that does not prove what was displayed before close.

Open **Inspector → Candle data & revisions**, select a closed candle and click
**Check selected closed candle**. This shows stored source observations, receipt
times and distinct OHLC/volume values. Aggregated intervals should be checked
through their native source intervals. Missing records cannot prove stability.

## The reported BTC A–B leg

The inspected leg spans September 21 at 17:30 IST to September 24 at 09:30 IST.
Two independent issues affected what was displayed:

1. On a 4h chart, an explicitly enabled 4h interval was moved behind smaller
   intervals in MTL priority. The fixed interval now keeps its duration priority.
   Largest enabled duration wins separately for each direction and inside/outside
   group. A deliberately disabled 4h interval still cannot win.
2. The independent 4h chart detector found a bearish FVG but the default open-only
   filter hid it after price filled it. The default now includes recent filled
   gaps, with a **filled** label, lighter fill and dashed outline. Open-only remains
   available when that is the intended view.

The stored native 4h data identify a bearish gap with bounds **85,906.5–85,959.0**,
origin September 23 at 04:00 UTC, confirmed at 16:00 UTC. Independent reads of
Delta's native 4h data and aggregated 1h/5m data agreed on the relevant candles.
The TradingView screenshot has different numerical boundaries; matching the
priority does not establish exact candle-data or Pine execution parity. We retain
the actual provider data instead of adjusting prices to fit a screenshot.

FVGs use confirmed closes. Current-chart boxes start at confirmation and stop
at the observed fill; labels are smaller and fills more transparent. MTL boxes
follow the selected leg settings. Distant unselected chart FVGs no longer expand
the candle scale; selecting a zone allows its bounds to be inspected. These are price-structure observations, not
proof of institutional orders or a guaranteed entry.

## Liquidity and footprints

See [Reading live footprints and resting liquidity](READING_LIVE_FLOW_AND_LIQUIDITY.md)
for the full guide. Full-book sequence/checksum checks concern resting-depth
integrity; they do not certify completeness of the separate, unsequenced trade
feed. Downloaded OHLC cannot reconstruct missing footprint executions or old
limit-order books. Hidden stop-loss orders remain unavailable publicly.

## Market-neutral name shortlist

| Name | What it communicates |
| --- | --- |
| **VenueLens** | Market data, price structure and order flow across venues |
| **Market Observatory** | Continuity with the existing product identity |
| **FlowAtlas** | Navigation through price and volume information |
| **SignalHarbor** | A workspace for research and conditional alerts |

VenueLens is the preferred name. Domain availability and name/trademark conflicts
have not been cleared. No registration or product rename has been performed.

A cheap first year can have a much higher renewal price. On the checked
[Namecheap .xyz page](https://www.namecheap.com/domains/registration/gtld/xyz/),
ordinary first-year registration was $2.00 and renewal $21.48, with a listed $0.20
ICANN fee; checkout, premium names and promotions can differ. Changing domains
later requires updating client links and the application's allowed origin.
A domain provides a stable name, but availability still depends on a running
server. Keeping the recorder on an always-on host is a separate hosting decision.

## Verification

- 227 Python regression tests passed, including full-book reconstruction,
  sequence/checksum rejection, managed-origin rotation, candle revisions and the
  reported BTC leg. The Node checks and JavaScript syntax checks passed.
- An isolated public browser at 3440px verified the new volume default, the
  inspector audit, checked full books, advancing footprint receipts, quantity
  conservation, candle-coloured price lines, the filled 4h BTC FVG and companion
  chart default. No JavaScript exceptions or horizontal overflow were observed.
- The actual saved BTC A–B leg returned a 4h bearish FVG and a 1h bullish FVG
  through the public API after the priority fix.
- Stopping only the verified managed tunnel produced a replacement public
  address with the same app process. Stored trade and depth receipt times advanced
  during the recovery. This does not simulate or prevent a laptop/internet outage.
