# Client feed and funded-account priorities

Client information supplied on 4 October 2026: broker XM, current funded firm
SharkFunded, trading through MT5. Exact terminal server, gold symbol, account
currency, account type and SharkFunded program/stage have not been identified.
XM is not assumed to supply SharkFunded's execution feed. Each account/server
must have its own instrument identity and specifications.

## Next practical slice: execution-matched observations

This is a proposed connector, not an account connection made in version 0.8.
The system must support funded and personal accounts without coupling data
adapters, market detectors or risk policy to one firm's name.

The practical connection sequence is:

1. The client logs into the actual execution account in MT5. Prefer a separate
   terminal instance using investor access if the broker/firm supports it. The
   user enters credentials directly in MT5; our dashboard does not collect them.
2. Configure a local feed profile: explicit terminal path, expected server,
   locally pseudonymous account identity and exact gold symbol including any
   suffix. Reject a disconnected terminal or unexpected account/server instead
   of silently attaching to another installed MT5 instance.
3. A small isolated bridge reads ticks, closed bars and contract specifications
   through an allowlist of documented MetaQuotes functions. No `order_send`,
   order modification, account switching or execution endpoints. Market data
   flows into the journal and then the chart/features, with source provenance.
4. Optionally, with explicit account-monitoring scope, read equity, balance,
   positions and transaction history locally for cash-risk/headroom calculations.
   The market-only slice needs none of those private account records.
5. Bind a separately versioned account-risk profile. A funded profile records
   that firm's actual program/stage/agreement; a personal profile records the
   client's own limits. Changing the firm changes this policy. A different server
   or contract changes the feed profile and its instrument specifications too.

Investor access is server-enforced: MetaQuotes states that it permits price and
account analysis but not trading. If the bridge attaches to a master-authorized
terminal, read-only is an application boundary, not a broker-side permission
guarantee. Keep those two claims separate.
[MetaQuotes authorization documentation](https://www.metatrader5.com/en/terminal/help/startworking/authorization).

The terminal and bridge must remain running on the client's PC or their own VPS
for continuous observation. Outages and stale quotes must be visible; no prices,
fills, stop paths or drawdown headroom should be interpolated across unknown gaps.

Use a read-only adapter to the client's locally running MT5 terminal through
MetaQuotes' documented Python integration. Explicitly bind a terminal/server
and selected symbol; do not silently initialize an arbitrary terminal/account.
Read bid/ask ticks, complete historical bars and symbol specifications. Keep
source market time, UTC receipt time, broker/server identity, price basis and
historical/revision status in the same auditable event pipeline.

Before admitting MT5 bars, extend the normalized model for broker bid/last OHLC
basis, tick-count volume and the instrument's trading calendar. Current native
bars assume UTC-aligned continuous intervals, suitable for the implemented Delta
perpetuals; an MT5 daily or four-hour bar must not be shifted to UTC midnight to
fit that assumption. Preserve reported boundaries and distinguish scheduled
market closures from missing observations. Broker calendars, DST and funded
daily-loss reset times are separate definitions; none should be inferred from
the laptop timezone.

MT5 bars expose tick_volume, real_volume and spread. Tick volume counts updates;
it must not be represented as centralized gold exchange volume. real_volume may
be unavailable; zero does not establish zero market activity. Bid/ask tick
updates are not a complete executed trade tape. Any broker depth is broker/venue
specific and must not be called a global gold order book.

Query point, tick size/value, contract size, min/max/step lots, stop/freeze levels,
symbol currency and trading availability from that account. Normalize chart
prices and manual plans to the actual contract. Preserve separate Delta PAXG,
Tiingo XAU and MT5 broker instruments: no transplanting exact PAXG entry/SL/TP
prices to an XM or funded-account contract. Account cash-risk estimates require
quantity, the account currency, fees and server-specific specifications; the
existing drawing measures price distances only.

Optional account/position reads should be explicitly scoped and locally stored.
Connection must not enable order submission. No passwords should be pasted into
chat, sent to external services or committed into source.

Primary API references checked 4 October 2026:

- [MetaQuotes: bars and UTC/history limits](https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesfrom_py)
- [MetaQuotes: ticks](https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksfrom_py)
- [MetaQuotes: symbol specifications](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfo_py)
- [MetaQuotes: profit calculation](https://www.mql5.com/en/docs/python_metatrader5/mt5ordercalcprofit_py)

## Funded-account protection before automation

Build a versioned rule profile for the client's exact SharkFunded program,
evaluation/funded stage and purchase agreement. Its current official website
lists multiple programs with different objectives and restrictions; a generic
fixed daily/max loss percentage is not a defensible default.

Record static/trailing drawdown formula, balance versus equity basis, treatment
of open P/L/fees/swaps, reset timezone and daylight saving, total and daily loss,
any floating-risk limits, news/overnight/weekend restrictions and applicable
automation permissions. Show headroom, estimated trade cash risk, spread and
rule conflicts before an entry decision. Unknown rules must be marked unknown,
not treated as permission. Reconcile the profile against the actual dashboard
and agreement; public marketing tables are not sufficient account configuration.

Primary reference: [SharkFunded](https://sharkfunded.com/), checked 4 October 2026.
The public page and [terms](https://sharkfunded.com/terms-and-conditions) are
research context, not authorization to access an account or accept agreements.

## BTC as a separate research market

Version 0.8 implements BTC as a separate market at the user's request. Public
Delta India discovery on 4 October 2026 confirmed BTCUSD, live/operational,
perpetual futures, 0.001 BTC contract value and USD 0.5 tick size. Collection and
the chart now use independently scoped candles, OI, book, tape, drawings and
health. Registry, packet routing and OI storage were generalized before BTC
ingestion. BTC paper rules stay disabled pending its own evaluation and cost
model; adding observations does not validate a trading signal. See
[multi-market design](MULTI_MARKET.md).

Keep Delta BTC perpetual and any MT5 BTC CFD separate. Availability in the funded
account must be checked there. A BTC/gold relationship is a testable hypothesis;
do not add BTC as an automatic gold-entry confirmation without out-of-sample
evidence across regimes and realistic costs.

Primary references: [Delta API](https://docs.delta.exchange/) and
[BTCUSD public product](https://api.india.delta.exchange/v2/products/BTCUSD).

## Implemented versus proposed

Version 0.8 implements separate BTC market capture and preserves the version-0.7
independent current-chart FVG/origin controls. MT5 connectivity and configurable
funded/personal account risk monitoring remain proposed. No broker account
connection, trading permission, execution, signal probability or statistical
edge has been added in this release.
