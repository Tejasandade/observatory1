# Multiple markets, version 0.8

## Registry and adapter boundary

`gold_observatory/instruments.py` defines stable venue instruments, presentation
metadata, quote currency, available data capabilities and paper eligibility.
Current identities are `delta:PAXGUSD`, `delta:BTCUSD` and `tiingo:XAUUSD`.
BTCUSD is a Delta India perpetual, not spot Bitcoin or an MT5 CFD. PAXGUSD is
tokenized gold, not broker XAUUSD. A common underlying is a relationship to
research, not permission to merge prices, volumes or trade signals.

Additional USD perpetuals can be registered without changing features, chart
tools, history routes or the UI. Discovery must verify that each is live and
operational and has positive finite tick/contract specifications. Each market
has its own retrying collection tasks; failure of one discovery does not prevent
another market starting. Current Tiingo adapter verifies XAUUSD only. New
providers, contract types, currencies or negative-price markets require tested
normalization and explicit unit/time semantics before registration. This is an
extension boundary, not a claim that every market is supported today.

## Independent collection and analysis

Each Delta market collects six native OHLC frames, OI candles, top-15 WS book
snapshots, live unsequenced trade receipts and separate REST fallback samples.
The shared single writer journals and validates explicit instrument routing.
REST candle/OI responses may omit symbol: their request instrument must travel
with the packet. Embedded symbols, where provided, must match. Unknown routing
is quarantined rather than guessed. Source/market event times and UTC receipt
times remain distinct. The five-second existing future-timestamp tolerance is
not an adjustment to provider clocks; live paper entries reject future quotes.

Feature series, quotes, books, trades, OI intervals and health are keyed by
instrument. Drawings, manual levels, A-B/current-chart zones, paper history and
historical diagnostic displays follow the same selected identity. Selecting an
OTC reference no longer displays a PAXG book/tape in that workspace. Unsupported
capabilities are labelled unavailable. Ruler conventions are stored by market;
BTC defaults to USD price units rather than an invented broker pip. Venue tick
counts and candle price scales use discovered tick size.

## Storage and reproducibility

Schema 2 is additive. `raw_messages` and `quality_issues` gain nullable instrument
routing; `open_interest` gains instrument and a composite interval index. Existing
OI bodies already contain the identity and are backfilled into the index. Old
raw packets without routing preserve their legacy gold meanings; all new
provider packets carry the identity. No event/feature IDs or historical data are
rewritten. OI deduplication, corrections and history use instrument/frame/start
keys. Equal BTC/PAXG interval timestamps cannot replace one another.

Exports include market definitions and archived implementation, routing and
checksums. Both-market OI replay is verified from the saved raw packets. Restore
a complete version-0.7 source + database backup to roll back; running old
PAXG-only code against a new multi-market OI journal is not a safe rollback.

## Practical resource limits

Native price and OI projections retain at most 600 bars per market/frame. Derived
views use complete contiguous buckets. Current-chart pattern scans are bounded
to 600 bars. Historical chart reads remain paged on demand, with a 3,000-bar
browser view limit. BTC startup backfill is 360 native bars per frame; there is
no automatic deep-history download. CLI history accepts `--instrument
delta:BTCUSD` and writes research history separately from live decisions.

Live tape/book capture grows the disk journal; bounded chart memory does not
mean bounded storage. More active markets need measured disk/CPU budgets,
archive retention and eventually segmented append-only archives. The present
single-process workstation is not a distributed institutional ingestion service.

## Research eligibility

BTC observations do not inherit gold's experimental paper rules. Its paper
eligibility is false until BTC-specific rules, costs and validation are defined.
The historical evaluator records explicit tick assumptions and skips additional
markets without their own supplied tick grid; generic bps scenarios remain
diagnostic assumptions, not verified fees. Nothing here promotes a signal,
assigns a probability, places an order or assumes BTC confirms a gold entry.

Broker feed profiles and account risk profiles are separate future interfaces:
see `CLIENT_FEED_ROADMAP.md`. Changing funded firms must not require rewriting
market detectors. Changing execution servers creates a separate feed identity,
even if both accounts call their symbol XAUUSD.
