# Historical chart coverage — verified 6 October 2026

Price candles and trade receipts are different archives. A provider's candle API can supply old OHLC and total venue volume without supplying the individual trades needed for old footprints, seconds or received-trade tick bars.

## Verified Delta price-history starts

Bounded public API checks found these earliest returned intervals (UTC). The probe requested three days before the first daily candle and the following day. This verifies these available starts; it is not a full audit of every intervening candle.

| Native interval | PAXGUSD | BTCUSD |
|---|---|---|
| 1m | 19 February 2026, 13:54 | 29 December 2023, 13:26 |
| 5m | 19 February 2026, 13:50 | 29 December 2023, 13:25 |
| 15m | 19 February 2026, 13:45 | 29 December 2023, 13:15 |
| 1h | 19 February 2026, 13:00 | 29 December 2023, 13:00 |
| 4h | 19 February 2026, 12:00 | 29 December 2023, 12:00 |
| 1d | 19 February 2026, 00:00 | 29 December 2023, 00:00 |

## How many candles can be available?

These are **elapsed interval ceilings**, as of 6 October 2026 13:03 UTC, before missing intervals and provider retention differences. They are not counts already downloaded or a guarantee of complete history. The full daily API sample returned 230 PAXG and 1,013 BTC daily rows, including the current day.

| Interval | PAXG potential closed slots | BTC potential closed slots |
|---|---:|---:|
| 1m | 329,709 | 1,457,257 |
| 5m | 65,942 | 291,451 |
| 15m | 21,981 | 97,151 |
| 1h | 5,496 | 24,288 |
| 4h | 1,374 | 6,072 |
| 1d | 229 | 1,012 |

For 2/3/10/30/45m and 2/3/6/8/12h, the ceiling is elapsed time divided by interval length; the actual chart count also requires the constituent native candles. No flat candles are invented to fill missing intervals.

The daily sample spans **9 monthly periods / 4 quarterly periods / 2 half-years / 1 year for PAXG**, and **35 months / 13 quarters / 7 half-years / 4 years for BTC**. First and developing periods are partial. PAXG began in 2026, so it has **zero completed calendar years** and one developing 2026 summary. An annual selector cannot create years before this instrument existed.

## Browser limits versus total history

Each chart keeps a bounded working window of at most 10,000 price candles. This keeps multiple charts responsive; it does not cap the disk archive or the provider's total history at 10,000. Scroll left or use Older candles to page further back. Go to UTC loads a period directly. When a window fills, browsing switches to an earlier window. Latest restores current data. Loading higher intervals automatically requests coarse native history rather than rebuilding years from a short minute buffer.

Delta permits up to **2,000 candles per provider response**. Our chart API returns at most 300 display candles per page, with bounded extra native inputs for resampling. Paging respects rate limits and leaves live research inputs separate. Older history may take several seconds to arrive. Source outages, empty results, listing dates and gaps are disclosed.

## Footprints, seconds and ticks

Their historical start is the first persisted Delta websocket trade receipt in this installation. This pilot began collecting the dedicated receipt archive on 6 October 2026. An earlier minute candle's total volume cannot reconstruct its buy/sell trades or prices of individual executions. The archive persists across restarts; restart/disconnection gaps and unsequenced duplicate ambiguity remain recorded.

Footprints show captured sell × buy, grouped price rows, delta = buy minus sell, and unknown side separately. Row grouping and additional screen aggregation preserve totals but are not a guaranteed one-tick, complete exchange footprint. Low zoom and periods without receipts show price candles, rather than a blank chart. Footprint mode automatically chooses captured activity; estimated candle pressure remains a separate selectable display.

## XM and Tiingo

XM gold is an independent broker CFD feed. History depends on the connected terminal's available symbol history and its Max. bars in chart setting, plus broker retention. There is no universal maximum we can honestly assert without querying that terminal. Its activity is broker tick volume; it has no verified executed trade tape for footprints.

Tiingo uses the saved reference archive and the configured provider request budget. Delta history does not backfill Tiingo or XM candles. Source identities, prices and volumes are never merged into one gold tape.

Sources: [Delta historical-candle API](https://docs.delta.exchange/#get-historical-ohlc-candles), [MetaQuotes available terminal history](https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesfrompos_py). Local checks: artifacts/history-probe-v19.json and artifacts/history-limits-v19.json.

## Downloading the available candle history

On the owner laptop, double-click **Download-PAXG-History.cmd** or **Download-BTC-History.cmd**. These download the six native intervals (1m, 5m, 15m, 1h, 4h, 1d) from the verified history-start date through closed data. Other minute/hour/calendar views can be derived from native candles; historical seconds, ticks and footprints cannot be recovered this way.

Each successful page is committed to `data/candle-downloads/history-cache.sqlite3`. Rerun the same command to resume after stopping it or restarting the laptop. Downloads request at most 2,000 interval starts per page, space requests by at least two seconds and respect rate-limit backoff. The CSV for each completed timeframe contains UTC open/close times, OHLC, total venue contracts and download time. Its manifest reports actual rows and missing requested slots. An empty provider interval stays empty. It is possible to retrieve all rows the API makes available in the requested range; it is not possible to guarantee that the provider exposes every historical interval.

This compact cache is **separate from live decision journals**, and from 7 October serves read-only chart history directly. Saved pages load without another provider request when they cover the requested page; missing pages can still use on-demand provider history. Imported candles never enter the autonomous engine. CSVs contain candle totals, not a complete order-flow tape.

Example for a selected interval/range:

```powershell
python -m gold_observatory download-candles --instrument delta:PAXGUSD --frame 1m --start 2026-02-19 --end 2026-10-06 --destination data/candle-downloads
```

The 6 October daily check downloaded **229 closed PAXG daily candles**, 19 February–5 October, with zero missing daily slots in that requested range. On 7 October the full six-native-frame PAXG download was started from 19 February through the latest closed data. The current actual counts and missing slots are in `data/candle-downloads/PAXGUSD-manifest.json` once it completes; progress is in `artifacts/paxg-history-download.log`. Successful requests do not guarantee every minute exists.

## Why captured buy/sell bars used to stop near the present

Captured buy/sell mode had drawn only receipt totals, so old provider candles had no activity bars. The updated **Total volume + captured buy / sell** view shows provider candle totals in blue across loaded history, with captured aggressive sell/buy in red/green only where receipts exist. The legend separates **Venue total** from **Captured** subtotal; they are never added together. Missing splits show unavailable, not zero. The SMA uses provider totals on ordinary candle charts and receipt totals on captured seconds/tick charts. The candle-pressure estimate remains a separate choice.
