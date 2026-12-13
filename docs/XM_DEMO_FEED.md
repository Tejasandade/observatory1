# Local XM demo feed — 0.12

0.12 adds the independent [continuous analyst](CONTINUOUS_ANALYST.md) and a
checked application UTC estimate. The previously observed ~8s residual was
independently traced to the PC's slow Windows clock. Raw worker clock values
remain intact; normalized local observation times now use the recorded collector
UTC correction. The broker's session mapping remains estimated, not certified.

This release attaches to the already logged-in **XM demo** desktop terminal on
this PC. It exports allowlisted market data for `GOLD.i#`; it does not request
passwords, export account balances/positions, submit orders or claim parity with
the client's funded account. The source is an **XM broker XAU/USD CFD**, not
CME/COMEX, global gold volume or a centralized exchange order book.

## What the trader can see now

Choose **XM demo - GOLD.i# CFD**, select an interval, and select **Live** in the
candle inspector. Developing Bid open/high/low/current close, accumulated
**XM Broker Tick Volume**, live bid/ask, current spread, range, body/wicks, change
from open and a mapped interval countdown are available. Tick counts measure
broker quote activity; they do not represent contracts traded, buying/selling
direction or global participation. Tick-count/full-bar comparisons are not
time-normalized: an early forming candle cannot be directly compared with an
entire completed candle as a final activity reading.

The worker polls quotes every 0.5s and native bars/counts every 2s. SSE display
updates target 0.5s. These intervals are polling targets, not guaranteed latency.
The UI displays snapshot age and stale quote indications. An unchanged quote's
observation timestamp is not refreshed by a heartbeat. During the initial 30s
after a mapped candle rollover, the previous bar is held out of confirmed
analytics. Where a contiguous earlier baseline is available, it appears as an
explicitly older confirmed reference with its ending timestamp. That display
does not confirm a developing pattern or create an entry.

**Closed** mode retains completed-bar features and the 40-bar tick-count chart.
Drawing controls, chart-only EMA/previous source-day levels, FVG/origin proxies,
A–B MTL and historical navigation remain available. Patterns are descriptive;
the origin-candle overlay remains an experimental OB proxy.

## Entry workflow

Draw a level/zone **on the XM market**, select it, and click **Use for entry**.
Specify direction, target, hard invalidation, confirmation frame, watch expiry,
minimum R:R and a round-trip cost allowance. The existing experimental model
observes a new contact, a closed reclaim and later closed follow-through, then
checks fresh same-market bid/ask, spread, chase distance and estimated net R:R.
Costs/slippage are user assumptions; the system has no actual broker fills.
Missing costs and unavailable/stale feeds block an entry assessment. Stops and
targets are the trader's explicit geometry, not statistically optimized levels.
See [entry rules](ENTRY_ASSISTANT.md).

No perfect-entry or predictive-probability claim is supported. Demo feed levels
must not silently become recommendations for a different account's prices.
XM autonomous paper signals remain disabled pending source-specific research.
No cash sizing, account exposure or funded-program loss limits are connected.

## Verified capabilities and limitations

API observations in this demo verified Bid charts, two decimal places, tick size
0.01, tick value 1 USD, contract size 100, minimum lot 0.01, maximum 50 and lot
step 0.01. These are broker specification fields, not an assumption about other
symbols/accounts. The adapter captures six native intervals (1m, 5m, 15m, 1h,
4h, 1d), seeds up to 600 terminal bars each, and polls the latest three thereafter.
Existing local aggregate views require complete contiguous source inputs.
Market closures and unavailable history are not filled with synthetic candles.

Sampled real volume and tick last/real-volume fields were zero. Reported book
depth was zero and a tested market-book subscription/get did not return usable
quantities. The UI ladder alone does not prove actual depth. Broker trade flags
were not verified as aggressor-side executions. Therefore this source supplies
**no verified OI, executed footprint, CVD, volume bubbles or liquidity heatmap**.
It also supplies no traded-volume VWAP/weighted-price proxy. Delta markets retain
their separate venue data and limitations.

## Clock handling — still estimated

The API's numeric tick clock was approximately three hours plus eight seconds
ahead of the independently checked UTC clock. This adapter preserves all raw
tick/bar timestamps and records the candidate 10,800s session mapping. Mapped
bar boundaries and the countdown are **estimated, not verified UTC alignment**.
The observed residual remains visible in product metadata. A residual exceeding
15s quarantines that packet and blocks XM entry checks. A later native bar and
30s admission delay are both required before a bar enters confirmed analytics.

Quotes are timed by **local observation at the collector**, not an invented
broker event time. Those receipt observations are usable for local freshness,
but do not establish true quote generation time or transport latency. Fixed
offsets can differ across DST/historical periods; historical mapped bars are
context only until the mapping is independently verified for each period.
Execution validation explicitly skips estimated broker-session data even if
someone supplies a tick grid. Cross-market timing claims remain unsupported.

## Local setup and restart

The worker reads `.secrets/mt5-demo.json`, which pins the intended installation,
demo identity, exact server/symbol and isolated connector package directory.
It contains no password and is excluded from source/export backups. The official
connector is isolated in `artifacts/mt5-local-runtime`, keeping its NumPy version
out of the main app environment. Recreating this PC requires reinstalling that
optional runtime and securely recreating the private pin configuration.

Start with `Start-Observatory.cmd`; open <http://127.0.0.1:8765/>. The intended
MT5 desktop terminal must remain connected, and the PC must remain awake.
Switching demo/account/server stops this collector; reconnects retry every 5s.
The code uses read-only API calls, but the existing terminal still has trading
permission. This is **not investor-password-enforced read-only access**. The
separate strict investor probe remains unchanged for future real-account work.

No VPS, remote bridge or public deployment is included. The web app is loopback
only and has no user login; do not expose it publicly. All raw source packets,
normalized observations and feature/thesis revisions remain in the local journal.
Faster startup filters historical non-candle messages to the exact bounded live
projection; it does not delete them or omit candle revisions from feature repair.
