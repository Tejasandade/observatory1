# Learned trade-quality model · 2 November 2026

The new model **did not establish an improvement or a reliable profitable entry
engine**. It is implemented, trained, restored and independently replayed, but
none of its asset/timeframe combinations passed the earlier qualification check.
No model was promoted to client signals or live execution.

## What was implemented

The objective is the modeled net return of a specific long/short trade, with a
second head estimating the probability of a positive net return. It does not
substitute next-candle colour accuracy for trading performance. Actions are
considered at every completed native bar; the old indicator/pattern setup rules
do not choose the training examples.

- **Price XGBoost control:** separate net-return regression and positive-return
  classification, using completed price/venue-total-volume context and costs.
- **Economic XGBoost:** identical fitting budget plus lagged same-venue
  mark/index basis, funding-rate history, OI changes and measured peer context.
- **Economic blend:** equal-weight economic XGBoost and regularized linear
  return/classification heads. This checks whether a simpler model stabilizes
  the nonlinear one; an ensemble is not assumed to improve performance.

The models use 44 numeric features. Positive and negative peer relationships
are measured from preceding observations; no permanent BTC/gold inverse
correlation is assumed. Current news items and collector-health diagnostics
are not backdated or turned into predictive features.

The trade contract is fixed before fitting: 1.5 prior ATR price risk, 2R target,
maximum 12 native bars, modeled next-open fills with explicit adverse execution
costs. A proposed entry needs predicted net return at least +0.10R and a positive
return probability at least 0.40. The probability is not an accuracy guarantee;
the decision prioritizes expectancy and payoff asymmetry, rather than assuming
that a profitable 2R-target strategy must win more than half of its trades.
Qualification also requires positive earlier portfolio evidence.

## Data and chronological separation

Both Delta PAXGUSD and BTCUSD were prepared on 5m, 15m and 1h over March–October
2026, with context from 25 February. Verified frozen native candles were reused;
missing BTC history and hourly mark/index/OI/funding were obtained from Delta's
public market-data endpoints. The acquisition made 70 distinct saved public
requests. Two missing hourly BTC OI observations remain missing, with no
forward-fill. All reference windows require 73 contiguous completed hours and
an additional assumed one-minute publication lag.

The source manifest checksum is
`8056191fac5e24d330ebbe0f2f5ad1137721be8738b5bfc1734629ee3eebce69`.
Raw requests, product/index identities, normalized data, rejection details and
hashes are preserved in `artifacts/trade-quality-inputs-20261102`.

The initial downloader stopped after a provider connection failure. A subsequent
resume exposed a tuple/list comparison defect. The original acquisition plan was
preserved and an explicit implementation repair recorded before any model fit;
the data range/provider/rate limits and model targets were not changed. Saved
pages were reused. Both acquisition plans remain available for audit.

The dataset contains **396,392 related counterfactual action records**; 127,454
pass the modeled entry cost/geometry check and 127,263 have resolved modeled
labels. These are **not independent trades**, and both sides/timeframes share
price outcomes. Most rejected BTC 5m actions fail cost relative to price risk.

Four forward monthly evaluations cover July, August, September and October.
Each fold uses 90 earlier days of model fitting, then 15 separate days for
probability/return calibration and 15 subsequent days for qualification. Crossing
outcomes are purged. Fitting uses a stride of four native bars and equal total
cohort weight, without class balancing. The folds contain 12,739, 11,973, 11,509
and 11,317 resolved fit records respectively. Sparse cohorts remain sparse;
equal weighting is not evidence of equal statistical support.

These are previously explored price periods and final provider revisions.
Historical publication/receipt timing and actual broker fills are unverified.
The hourly lag is an assumption, not point-in-time certification. No independent
live reliability claim follows from this historical experiment.

## Results

The following are **diagnostic proposals before the earlier qualification gate**.
They are displayed to expose the model's failure rather than hide it behind an
empty qualified portfolio. R includes declared fee/cost allowances; it is not an
account percentage or a realized cash return.

| Cohort | Price control proposals / mean R | Economic XGBoost proposals / mean R | Blend proposals / mean R |
|---|---:|---:|---:|
| PAXG 5m | 0 / — | 1 / +0.612 | 0 / — |
| PAXG 15m | 82 / −0.071 | 24 / −0.361 | 4 / −0.306 |
| PAXG 1h | 0 / — | 0 / — | 0 / — |
| BTC 5m | 0 / — | 0 / — | 0 / — |
| BTC 15m | 0 / — | 0 / — | 0 / — |
| BTC 1h | 1 / +1.551 | 0 / — | 0 / — |

The isolated one-trade gains establish nothing. On the only cohort with a
material number of proposals, adding economic inputs made the observed
after-cost result worse. The blended model reduced proposals but did not
establish a positive return. **Qualified test admissions: zero in every model
and cohort.** Earlier qualification had inadequate counts or a non-positive net
lower bound. Some BTC cohorts lacked even the earlier calibration support.

The fixed cost and risk policy is conservative: both notional-leg taker/GST
fees are floored at the existing declared allowance (PAXG 1.25 quoted units,
BTC 120), with separate spread/slippage. Actual historical maker queue fills,
fee changes and funding cash flows are not reconstructed. Funding-rate OHLC is
an input, not proof of settled funding payments. Double-cost and delayed/
adverse-funding execution scenarios are implemented, but no qualified base
portfolio existed to stress; empty stress portfolios do not establish safety.

## What the result means for Candlex

XGBoost is one modeling tool, not a source of information by itself. Adding more
heads or indicators cannot demonstrate profitable signals when the measured
conditional advantage does not exceed costs. The simpler and augmented models
must earn deployment through evidence; this experiment did not do so.

The existing published entry signals remain experimental and do not acquire a
profitability claim from this work. The independent PAXG 15m paper candidate's
registered rules/evidence are preserved. Existing per-account news/holding/risk
checks and Telegram routing are unchanged.

The previous same-venue reference XGBoost colour study achieved 44.8% next-candle
accuracy versus a 45.76% frozen forecast, without reliable directional/path
evidence. The earlier pooled receipt-causal flow study had only 479 PAXG and 709
BTC eligible historical origins, with inadequate calibration/test support. The
earlier spot-flow candidate also failed its incremental-information checks.
This work audited those results rather than treating those inputs as new or
already proven alpha.

The next research direction needs a different economic hypothesis or additional
timestamped information, not a relaxed qualification threshold. Candidates
include a different holding/exit contract with a new explicit protocol, actual
funding/basis carry economics, complete execution-flow evidence, and properly
timestamped actual/consensus macro surprises. These are hypotheses to test;
none is represented as a profitable shortcut. No failed variant should be
erased or its inspected history relabelled as untouched.

## Verification and operational impact

- All four saved native XGBoost model sets plus numeric linear coefficients
  restored successfully without pickle.
- **494,352 related prediction/action pairs** and 192 monthly portfolio views
  were checked. All 112 diagnostic paper paths reproduced, including the zero
  qualified portfolios and matched calendar-day controls.
- Verification used saved files, with no network or live market journal opened.
- The affected feature/model/input/candidate regression suite passed **46 tests**,
  with one existing multipart deprecation warning. This checks implementation;
  it does not establish trading accuracy or profitability.
- Source, test and service-health proofs accompany the study. No live model,
  strategy producer, account setting or order-execution adapter was changed.
- Training/preparation took **262.9 seconds**. Training uses the isolated research
  environment, one CPU thread, below-normal priority and a memory guard. The
  learning system adds no continuous training workload to the live service.

Protocol checksum:
`65a523b174cc63b852afded5cc0e7d11f35db07021705af021a2f72eb3e7135e`.
Report checksum:
`a165b8d6e3339d099b7d869aa8d7cc2f65246da12a0b1d25c3c8b1ffee67f390`.

Artifacts: `artifacts/learned-trade-quality-20261102/report.json`, `protocol.json`,
`replay-proof.json`, per-fold models/calibration/predictions and full paper paths.

Primary references: [XGBoost parameters](https://xgboost.readthedocs.io/en/stable/parameter.html),
[Delta market-data API](https://docs.delta.exchange/). These document the tools
and source semantics, not this strategy's predictive performance.
