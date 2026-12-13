# Continuous entry assistance and broker history — 0.13

## Trader workflow

Read the live analyst even when no thesis is drawn. It explains developing
movement, current spread, range excursions, failed/held range breaks and
source-specific horizon context. These are measurements and descriptive rules,
not proven forecasts. An upward forming candle does not establish a long entry.

For a client-directed entry test, supply a same-market zone, direction, hard
invalidation, target, confirmation interval, expiry, minimum estimated net R:R
and round-trip cost allowance. The existing `client-entry-v1` model remains
unchanged: post-arming contact, directional closed reclaim, then a subsequent
close through the reclaim candle extreme. Quote, chase distance, spread, costs
and R:R are checked afterward. This rule has not demonstrated predictive edge.
Waiting can miss a trade or produce a worse entry; it is a testable hypothesis.

The entry desk now separates:

- **Live proximity / developing reaction:** provisional and may disappear.
  An interval already open when armed cannot establish a retrospective reclaim.
- **Live R:R preview:** current ask for long, bid for short; client stop and
  target stay fixed. Unknown costs leave net R:R unavailable. The allowance is
  user supplied and cannot guarantee future slippage. This is not an entry signal.
- **Confirmed checkmarks / last assessed plan:** the persisted causal rule
  state and quote evidence. A preview never advances these checkmarks.

Live snapshots stream to the desk with the existing SSE loop. Paused updates
hide live proximity/risk previews; archived assessments retain their timestamps.
No orders, cash sizing, client account connection or funded-account limits are added.

## Evidence cards and horizons

Observation now displays the current analyst's live measurements and last
confirmed close timestamp. Interpretation shows the developing explanation
alongside the confirmed rule state. Historical candle inspection affects only
the inspector. Prediction is explicitly a model-validation status; it does not
become a moving forecast just because prices change.

Each horizon shows status and its last confirmed close. Strict feature warmup
still requires contiguous intervals. An additional `observed-close-path-v1`
display summary reports movement and path efficiency over up to 21 observed
closes, with the number of gaps disclosed. It is background context, excluded
from entry confirmation, saved signal assessments and validation claims.
Weekends and unverified missing periods are not filled or assumed equivalent.

## Native XM history

The pinned demo collector v3 reads MT5 W1 and MN1 in addition to six existing
intervals. Bootstrap is 600 bars per fixed interval and 300 per calendar
interval, including a forming bar; actual broker availability can be lower.
Native W1 opens were observed at Sunday 00:00 in **raw broker labels**. Monthly
bars use first-of-month labels and actual calendar month lengths. This does
not imply weekend trading or verify UTC. The +3h mapping remains estimated,
including historical/DST limitations; raw source labels are retained.

Broker W1/MN1 bypass daily aggregation. Quarterly, half-year and annual charts
aggregate completed native monthly bars and still reject incomplete groups.
Other sources retain their original UTC calendar and strict daily aggregation.
`resample-v2`, `forming-preview-v2` and `mtl-closed-v4` identify the revised view
behavior. MTL reads the appropriate native calendar archive; it remains a
retrospective annotation, with its existing contiguous-leg coverage requirement.

**Older candles / Go to UTC** requests at most 740 native rows from the pinned
broker worker, then returns at most 300 chart bars from persisted archives.
The browser remains capped at 3,000 candles; the engine remains capped at 600
per frame. Requests are bounded and time out after 20s; slow broker downloads
can temporarily pause quote polling, and normal freshness gates then block use.
Requests may complete later and populate the archive. MT5 terminal/broker history
limits still apply; this is not unlimited historical coverage.

History packets are historical, include no accepted live quotes or forming
bars, and preserve live collector health/specifications. They cannot create
live paper alerts, entry contacts or analyst decisions. Latest archive revisions
used for chart browsing are not historical point-in-time backtests. The event
journal preserves arrival timestamps/revisions for separate reproducible research.

Feed health now distinguishes **older closed history** from a dead broker feed
only when a fresh active forming interval and fresh collector receipts exist.
This does not relax confirmation readiness or assert that a gap is harmless.

All XM activity remains **XM Broker Tick Volume**, not executed gold volume,
COMEX/CME flow, verified depth or CVD. The demo is not the client's execution feed.
