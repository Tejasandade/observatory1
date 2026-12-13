# Native Delta net-payoff engine · 3 November 2026

The new research engine models 24-hour trades on native Delta BTCUSD and
PAXGUSD contracts. It is separate from the earlier funded spot experiment and
has not been promoted into client signals. **Neither admission policy passed
its historical profitability gate.**

## Concrete implementation

`gold_observatory/session_net_engine.py` builds causal action features and
explicit trade paths. Decisions occur every six hours, using completed hourly
price/volume context plus lagged basis, reference funding rate, open interest,
index and peer-asset context. Reference observations are at least sixty seconds
behind the decision. No historical buy/sell flow or news surprise is invented.

One shared shallow histogram gradient-boosting regressor predicts net trade R.
A regularized logistic classifier estimates positive-net-payoff probability,
with a separate Platt calibration period. This probability describes a defined
trade outcome, not next-candle colour. Both sides are counterfactual alternatives;
the chosen side is selected before inspecting any future payoff. A rejected
modeled fill cannot be replaced by its profitable opposite.

An entry waits an extra full hour after the decision. A three-prior-ATR stop
and a maximum 24-hour horizon define the path. Stop gaps get the worse opening
price; there is no optimistic target/stop ordering. One position per asset
prevents overlapping six-hour decisions from being counted as simultaneous
independent trades. Known study boundaries prevent new admissions inside the
last complete holding horizon; missing paths remain unknown.

Costs preserve the frozen native-contract fees and 18% fee buffer, round-trip
allowances (BTC 120 price units; PAXG 1.25), adverse spread/slippage/tick rounding
and 10.95% annual adverse notional carry. The stress case doubles costs/carry,
waits two hours and fills stops at the adverse entire bar extreme. Funding-rate
features are predictors; carry is an explicit adverse sensitivity, not a claim
of reconstructed exchange settlement debits. Current cost metadata is not a
verified historical fee schedule or executable book.

## Dates and failed results

The model fits on March–May 2026. Outcome-known rows are purged before June;
probability calibration uses June outcomes known before July. July–August is
qualification and September–October is the later evaluation. No threshold or
model fit was selected using the later evaluation result. These price periods
were inspected in earlier project work, so they are reused chronological
research, not certified untouched evidence.

The first frozen policy required expected net payoff of at least 0.15R and a
55% calibrated positive-net-return probability. It admitted zero trades: all
later calibrated probabilities were below about 48%, although some predicted
net payoffs exceeded 0.15R. This failed its sample and evidence gates.

A separately registered policy correction retains the identical learned
models, actual probabilities, predicted-payoff threshold, fees, paths and dates.
It removes the arbitrary majority-win requirement from an expectancy objective
and instead requires realized net-payoff confidence checks in June and both
later periods. This correction followed observing the first policy's zero
admissions and score distributions, and is explicitly post-primary research.
It is not an independent confirmation or a retrospective live rule change.

| Expectancy policy | Related modeled trades | Sum net R | 97.5% lower estimate of daily sum net R |
| --- | ---: | ---: | ---: |
| June calibration · base | 16 | −2.50R | −0.2163R/day |
| July–August qualification · base | 40 | −12.24R | −0.3619R/day |
| September–October evaluation · base | 31 | −0.68R | −0.1606R/day |
| September–October evaluation · stress | 27 | −3.45R | −0.1793R/day |

Both assets were negative in base qualification and evaluation. The later base
totals were BTC −0.1034R and PAXG −0.5756R. The June loss already prevents
qualification; later results do not override it. Lower bounds use fixed
seven-day-block resampling, with no favorable block selected after seeing the
outcome. Net R is a modeled normalized-payoff measure, not an account return,
actual fill, forecast accuracy or profitability guarantee.

## Verification and implications

Eight engine tests passed, including future-feature isolation, outcome purging,
adverse gaps, costs, missing paths, action selection without future payoff,
non-overlap and probability/expectancy separation. Independent offline replay
rebuilt 7,776 related decision/action rows and ten policy result paths. Safe
numeric tree inference and calibrated logistic inference matched saved model
predictions within 1.12e−16; independent net-R arithmetic within 4.45e−16.
The 6,022 resolved counterfactual action labels are not independent trades.

The trained models and paths use about 2 MiB. Training ran below normal process
priority with one numerical worker, without touching the live databases or
restarting Candlex. Models are exported as numeric JSON rather than executable
pickle files. Original live-entry producer protocols remain unchanged.

The immediate evidence gap is **positive, repeatable native-contract net
expectancy**. More sophisticated models and additional public price-derived
context did not establish it in these tests. Further research must be justified
by an economic hypothesis or genuinely new execution/order-flow information,
with its costs and availability measured. Historical OHLC cannot validate maker
queue fills; reducing fees by assuming such fills would not fill this gap.
The failed models must not be represented as profitable client entries.

Artifacts:

- `artifacts/session-net-engine-20261103`: frozen protocol, model exports,
  all decision/prediction rows, results and `replay-proof.json`.
- `artifacts/session-expectancy-20261103`: separate correction protocol and
  every calibration, qualification and evaluation path, including stress.

Primary report checksum:
`2679dbe90b640b71b87b0dcb1bdb30c3af456834bf0e977e4f723b78a0dd7cab`

Expectancy report checksum:
`1cb8e2d20cb16d7da784cd24fbecd624c935080398b294060dad0c5966ca2927`

Replay proof checksum:
`f9c95fdc584dbef22f3858e771b450bca67977d4b66a0a7dcc96000b29f5238d`
