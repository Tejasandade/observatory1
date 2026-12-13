# Captured buy/sell volume loading repair

Cause: the browser seeded 120 full footprint buckets before showing any trade-side totals. Higher intervals exceeded the four-second SQLite read deadline, then retried the same oversized request indefinitely. Saved BTC 1h data existed (four buckets read in about 0.4 s).

Changes:
- Optional `details=false` order-flow reads aggregate measured buy/sell/unknown totals without footprint cells, first/last-price sorts or duplicate-fingerprint grouping. Full footprints retain the original detailed path.
- Both main and companion charts start with four recent buckets (one for daily/calendar frames), alternating older pages and current data. Failed pages shrink to one bucket. Asset/frame/style changes reset the paging cursor.
- Single-bucket SQL avoids per-trade calendar conversion and GROUP BY sorting. Monthly summaries have a bounded 20-second worker deadline and 25-second main-chart browser deadline. Ordinary summary reads have six seconds; detailed footprints retain four seconds.
- Bounded 32-entry summary cache: live totals three seconds, monthly totals thirty seconds, historical pages sixty seconds. No new durable market storage or fabricated history.

Validation: ten trade-flow aggregation tests passed; chart math, flow renderer, companion-chart and asynchronous volume-loader checks passed. Live read-only checks cover BTC/PAXG 1h/4h/1d/1w/1M; results are in artifacts/volume-fix-20261031.json. Three pre-existing integration tests were excluded after the busy-lock fixture stalled across runtime event loops; no claim those passed.

Limits: captured quantities cover saved websocket receipts only. Laptop downtime cannot be recovered from OHLC volume. Empty splits remain unavailable, not zero or estimated. Large monthly reads can take several seconds on this laptop. No forecast, execution or signal gates changed.
