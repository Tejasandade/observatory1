# Provider verification and unresolved assumptions

Reviewed 3 October 2026 against official documentation and actual public API
responses. A documented capability, a live successful request, and a licensed
entitlement are different kinds of evidence.

## Delta Exchange India — verified public path

Live discovery returned `PAXGUSD`, product ID `123006`, `perpetual_futures`,
operational/live, contract value `0.001` PAXG, tick `0.01`. These are discovered
metadata, not hardcoded conversion rules. The underlying is a token, not the OTC
gold market. Actual probes verified candles, book and recent trades without a
key; live capture verified all six selected candle resolutions and `ob_l2`.

The adapter uses `https://api.india.delta.exchange/v2` and
`wss://public-socket.india.delta.exchange`. Channel migration makes older
examples unsafe to copy. New `trades` messages distinguish trade time `t` from
publish time `ts`; book `lts` is its update time. REST trades actually returned
a list with buyer/seller roles, unlike the nested example. These shapes have
separate normalization tests. REST trade snapshots are never counted as a
complete sequence of executions.

The documentation specifies weighted REST limits and HTTP 429 reset headers;
the adapter backs off and honors those headers. Polling is deliberately modest.
Public access alone does not establish redistribution rights. Delta's
[Terms of Use](https://www.delta.exchange/terms-of-use) extend their restrictions
to API data; client distribution remains an unresolved entitlement question.

Source: [official Delta API documentation](https://docs.delta.exchange/).
Local captured responses are in the ignored data journal, not repository
fixtures redistributed as a licensed dataset.

## Tiingo — access verified; account quota is limiting

On 3 October 2026 the new supplied token returned an XAUUSD bid/ask quote and
OHLC data for multiple resolutions. The 1m startup window was empty during the
weekend; startup now requests at least four calendar days for Tiingo. This
change has not yet been live-verified because the hourly allocation was exhausted.
The provider explicitly returned HTTP 429 with an hourly-allocation message.
No entitlement to higher request rates or redistribution is inferred.

A shared budget defaults to 40 requests/hour across all seven Tiingo tasks.
A 429 pauses that shared path for one hour. This conservative mode yields
multi-minute per-channel refreshes, not scalp latency. An account allocation
must be verified before raising `TIINGO_REQUESTS_PER_HOUR` or choosing streaming.
Delta continues independently. No plan was purchased or account setting changed.

[Official REST documentation](https://www.tiingo.com/documentation/forex)
describes top-of-book quotes, quote timestamps and historical OHLC. Authorization
is in an HTTP header, never a URL. Reference prices and quotes remain distinct;
no spot traded volume is inferred. Latency, price construction and commercial
storage/display rights still need account-specific verification.

## OANDA — a serious reference alternative

The client's chart is described as OANDA. Matching that price source could be
more useful than changing it. OANDA documents account-dependent instrument
access, configurable candle alignment and an authenticated pricing stream.
An account listing and sample comparison are required before selecting it;
access to XAU_USD cannot be assumed from an OANDA brand name alone.
See [instrument API](https://developer.oanda.com/rest-live-v20/instrument-ep/)
and [pricing API](https://developer.oanda.com/rest-live-v20/pricing-ep/).
No OANDA credentials were supplied and no adapter is represented as complete.

## COMEX GC / Databento — next professional-data candidate

Centralized futures data is a stronger candidate for studying gold-market
participation than assuming a crypto derivative represents it. Databento
documents CME Globex MDP 3.0 as `GLBX.MDP3` and provides historical/live data
interfaces. It is a candidate to evaluate against actual requirements and
entitlements, not a purchased or active integration.
See [official dataset documentation](https://databento.com/docs/venues-and-datasets/glbx-mdp3)
and [historical quickstart](https://databento.com/docs/quickstart/historical-data).
No subscription, cost, available depth schema or professional/nonprofessional
classification is assumed. Preserve individual contract data and explicit roll
rules before constructing continuous research series.

## Evidence that is still required

- Data-vendor approval/terms for the intended trader display, storage, derived
  datasets, research and any future redistribution.
- Measured latency distributions, feed completeness, source-clock error,
  corrections, rate-limit behavior under the actual plan, and outage recovery.
- Whether PAXG activity adds information beyond gold price alone. Weekend token
  trading, funding, venue microstructure and token basis can dominate it.
- Client-specific OB rules and identical-feed Pine comparisons. The supplied
  MTL V48 source defines custom FVG/C1/C2, not a separate OB detector.
- Statistical evidence for any discretionary pattern. None was presumed.
# Multi-market update, 4 October 2026

Version 0.8 adds the public Delta India BTCUSD perpetual as an independent
instrument. Live verification at 10:05 UTC confirmed product ID 27,
live/operational, contract value 0.001 BTC and tick size USD 0.5. Discovery validates
specifications before each market starts collection. BTC's six native candle/OI
frames, top-15 book, trade receipts and separate REST samples use the existing
documented India endpoints. The Tiingo account budget is shared only by Tiingo
tasks; BTC requires no private exchange key and does not spend Tiingo quota.

BTC volume is venue contracts and OI remains provider units. They are not global
Bitcoin volume or directional position-taking. Chart data, health and venue
activity switch together; an OTC reference has no substitute gold book/tape.
Live evidence is in `artifacts/live-check-v08.json`. MT5 read-only capture remains
a proposed separate execution-feed adapter, as described in
[client feed roadmap](CLIENT_FEED_ROADMAP.md).

Sources: [Delta API](https://docs.delta.exchange/) and
[public BTCUSD product](https://api.india.delta.exchange/v2/products/BTCUSD).
