# Persistent portfolio and funding investigation · 2 November 2026

**The new implementation did not establish a reliable profitable strategy.** A
positive 2026 adaptive-portfolio lead failed the longer price-history challenge,
including the diagnostic without funding costs. No strategy was promoted and no
live producer, client setting, Telegram routing or broker execution changed.

## Implemented hypothesis

`gold_observatory/persistent_portfolio.py` tests whether carrying exposure through
longer moves and paying fees on turnover works better than repeatedly resetting
short stop/target trades. Native BTC/PAXG hourly inputs feed 48/168/504-hour
momentum, a 168-hour volatility/correlation estimate, fixed volatility sizing,
quantity rounding and buffered daily or six-hour rebalancing. The primary
predeclared policy was daily trend; alternatives/control policies were fixed
before their evaluation. The adaptive policy smoothly combines trend and fast
reversion based on preceding slow-trend strength; it is not a trained forecaster.

The modeled account starts at $10,000. Maximum target asset weight is 0.5 and
gross target weight 1.0; positions can drift between rebalances. Costs include
current taker fees plus 18% GST, adverse spread/slippage and tick rounding.
Weighted-average position lots reconcile partial exits, increases and reversals
to the marked cash account. Funding sensitivities debit costs and never invent
funding income. Terminal liquidation is a declared modeled fill, not an observed
broker execution. Hourly gaps remain unknown and reset context.

The 10% drawdown circuit is a **local cooldown** followed by a rebased peak; it
is not a lifetime 10% account-loss cap or a prop-firm compliance guarantee. The
longer test demonstrates why those are materially different. Hourly worst-price
drawdown bounds are conservative diagnostics, not observed simultaneous paths.

## Execution and funding inputs

Four hundred compressed, checked-depth observations were sampled read-only from
the journal. Only normalized, checksum-verified top-ten levels were frozen. A
$10,000 notional book walk refuses to assume liquidity beyond those levels.
The 95th-percentile modeled spread/extra-impact allowances were PAXG $0.20 /
$0.167606, BTC $0.50 / $0.50 (minimum tick allowance for BTC). This short current
sample is not historical execution or broker-fill evidence.

Frozen current public product metadata gives PAXG a four-hour and BTC an
eight-hour funding interval. These are not verified historical schedules.
Public `FUNDING:` OHLC records are rate history, not actual paid/received cash.
No historical settlement ledger or executable spot-hedge history was established.
Consequently a delta-neutral funding-income strategy was **not** presented as an
executable profitable backtest. The `annualized_funding` field is not realized APR.

References: [Delta API](https://docs.delta.exchange/),
[funding schedule](https://www.delta.exchange/support/solutions?articleId=80001183756),
[funding calculation](https://www.delta.exchange/support/solutions?articleId=80001199725),
[fees](https://prod-landing-page.delta.exchange/fees).

## Frozen results

All returns below are cumulative modeled portfolio returns, not next-candle
accuracy, actual account returns, independent trials or annualized returns.

| Evaluation | Primary/lead | Base sensitivity | Cost/delay stress | Result |
| --- | --- | ---: | ---: | --- |
| Native Delta July–October 2026 | Original daily trend primary | −1.15% | −2.29% | Failed |
| Same period | Retrospectively selected adaptive lead | +2.57% | +0.51% | Positive lead; adjusted lower daily mean still negative |
| Native Delta 20 March–30 June | Unchanged adaptive lead | +4.37% | +4.17% | Positive earlier challenge; no independent certification |
| Native March–October combined diagnostic | Same adaptive lead | +7.12% | +4.84% | Related periods; lower-bound evidence still insufficient |
| 2021–2025 spot-price transfer | Same unchanged adaptive lead | −25.92% | −30.93% | Rejected; even the no-funding diagnostic lost 7.38% |

The native base is debit-only funding at the current assumed product interval;
stress doubles fees/friction, delays fills one hour and debits every four hours.
The longer base is an adverse annual notional carry debit of 10.95%; its stress
doubles execution costs and delays one hour. Funding income is always excluded.
These are sensitivities, not historical settlement costs.

The long challenge uses Binance spot BTCUSDT/PAXGUSDT prices with hypothetical
Delta-style costs, positions and shorts. It cannot verify Delta execution,
historical perpetual funding, borrowing or USD/USDT basis. The source is isolated
research; no derived model/signal is exported into client production.

The long dataset has 87,610 accepted hourly candles, ten shortened intervals
quarantined, and nineteen missing joint-grid hours. Unknown paths invalidate
reliability claims. Some related history was already inspected in earlier work;
it is not certified untouched. Adaptive maximum close drawdown was 30.91%, or
34.00% in stress. Positive long-only controls are not proof of predictive alpha.

## Reproduction and files

- `artifacts/persistent-portfolio-20261102`: 28 native policy/scenario paths,
  execution audit, frozen protocol, report and joint replay proof.
- `artifacts/persistent-portfolio-earlier-20261102`: 32 earlier/combined paths
  with unchanged parameters and separate protocol.
- `artifacts/persistent-long-history-20261102`: saved raw public requests,
  normalized/quarantined inputs, frozen transfer protocol and twelve paths.
- The native proof reproduced all 60 scenarios and 8,458 related order events.
  The separate long proof rebuilt all 87,610 accepted candles and reproduced
  twelve scenarios / 13,662 related order events. Both replayed without network
  or the live database. Cash/lot reconciliation errors were around 1e-10 USD.
- Twenty-seven affected local portfolio/candidate tests passed, with the
  existing multipart deprecation warning. Upstream trader-skill code was not run.

Report checksums:

```text
main:    5243be2b164331e65f13266b8d7e449b78140b16393e4e277681ba10d3775f4d
earlier: f7ed74c4a36e9780f00a3bbf70ef8d623d1b2aacea2a552a0d3aaeb10702a2de
long:    69221894aeda4544f6280a3202af967aaee4351a3558fa70d2f090e55fc58437
```

Do not retune these producers and reuse their protocol identity. A future
successor requires a new economic hypothesis/data contract and separate frozen
evaluation. Improving account-wide loss controls is worthwhile engineering, but
does not turn this rejected adaptive signal into established alpha.
