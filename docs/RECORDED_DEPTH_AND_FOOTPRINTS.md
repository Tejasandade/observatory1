# Recorded depth and footprint display — 7 October 2026

The heatmap checkbox now controls visibility, not server collection. The server
already journals normalized Delta displayed books. The chart reads this archive
through the authenticated `/api/depth-history` route on enable and when moving
to another historical window. Reloading a browser does not erase server history.

The route selects at most 1,200 actual snapshots for the visible window plus a
bounded ten-minute set for the live inset. Wider views are sampled, not complete
event replay. Top-15 websocket and REST coverage remain labelled. Invalid legacy
clock stamps are excluded. Samples are held at most five seconds; missing books
and outages are never reconstructed from candles. No new duplicate depth archive
is created, and no storage-retention settings are changed.

Green depth represents displayed resting bids, red depth resting asks. Intensity
represents relative displayed quantity. Orders can disappear through cancellation
or execution; these snapshots alone cannot distinguish the two. They do not show
other traders' untriggered stop losses or hidden liquidity, and do not establish
reversal probability. Data describes Delta PAXGUSD/BTCUSD, never CME/COMEX gold.

Detailed footprints hide ordinary filled candle bodies and show a slim OHLC
outline beside the captured sell × buy cells. Each row fills its actual price
bin. Empty/sparse areas remain empty. Candles without receipts show an outline
and `Split unavailable`. Zooming out restores ordinary price candles. The chart
banner retains unverified coverage; only known partial capture is labelled on
individual buckets to reduce repetition. No trade quantities were altered.

The original October 6 footprint renderer did not display missing-capture or
coverage labels. Its apparent completeness was not evidence of complete trade
capture. Historical OHLC totals cannot reconstruct earlier aggressive trades.

Native history requests can now return 600 candles. Local pages use a 250 ms
continuation delay instead of the former 3.6 seconds. Provider requests retain
backoff. Footprint retrieval runs independently, so it does not block the next
candle page; ordinary pressure/volume mode avoids that extra request. Browser
history remains bounded to 10,000 candles, with older pages available on demand.

Large native candle and depth pages use negotiated gzip compression. A sampled
600-candle page shrank from 1,781,139 to 211,014 bytes without changing values.
Compression is limited to these chart responses; live streams are not buffered.
Historical chart windows hide the forming-candle countdown, and identify the
header quotes / depth inset as current-market information.

## Verification

- Full regression suite: 212 passed before the final compression addition.
- Final focused depth/history/flow and compression checks: 13 passed.
- JavaScript flow, liquidity and live-display checks passed.
- Public browser: live capture healthy, no browser errors; 600 cached minute
  candles loaded in 1.14 seconds in one test, versus 7.88 seconds before
  compression. Timing varies with the connection.
- October 6 historical depth loaded from the archive; history rehydrated after
  browser reload. Unauthorized depth requests returned 401.
- Two-chart layout at 3440 px: companion footprints rendered, no page overflow
  or browser errors. Client grant remained enabled; no client sign-in performed.

Reports: `artifacts/public-depth-history-v24.json` and
`artifacts/public-multichart-footprint-v24.json`. The current private link is
recorded in `artifacts/pilot-status.json`; temporary addresses may change.
