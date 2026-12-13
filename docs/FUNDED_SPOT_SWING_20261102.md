# Fully funded spot swing engine · historical evidence

**Promotion decision: research only.** The unchanged 2026 extension failed its
registered check: a fresh account returned +0.32% at base costs and **−0.64%**
under double costs with the declared delay. The older historical pass below
does not override that failure. No client entry engine or broker execution was
enabled from these results.

The **fully funded spot** implementation passed all eleven registered
historical absolute-profit checks. Its modeled account grew from 10,000 to
**16,272.46 USDT (+62.72%)**, before personal taxes, between **8 May 2021 and
31 December 2025**. Maximum closing drawdown was **13.13%**. The 95% lower
three-month-block estimate of mean monthly log return was **+0.2045%**.

This is a qualified historical research candidate under the stated assumptions.
The prices were previously inspected, and the result does not certify future
profits, predictive alpha, current Delta futures entries or a prop-firm account.
The module remains separate from client signal publication and broker execution.

## Economic implementation

The original 63/126/252-day direction votes, 60-day ex-ante volatility sizing,
60% asset target cap, weekly rebalancing and five-percentage-point buffer are
unchanged. This is a slow BTCUSDT/PAXGUSDT long/cash allocation contract.

The new account pays the entire purchase notional from cash, including fees,
before crediting inventory. Buys are clipped to affordable quantities; reductions
execute first. No short, loan, leverage, cash yield, funding credit or perpetual
contract is available. Cash remained nonnegative on every modeled order.

This implementation uses spot price histories from the same venue and quote
currency as its hypothetical spot contract. It does not reinterpret them as
Delta fills. Binance describes funding as payments between perpetual-contract
holders; its [funding documentation](https://www.binance.com/en/support/faq/detail/360033525031)
is distinct from spot transaction fees. Zero funding here follows the fully
paid ownership contract; the original perpetual funding reserve remains intact
in the original experiment.

Current public spot tick, lot and minimum-notional filters were frozen. Quantity
and price grids are deliberately coarser compatible multiples, and the minimum
trade notional is at least 10 USDT, above the observed current 5-USDT filter.
Historical filter schedules and historical executable depth are not verified.

## Costs and results

The modeled fee is **0.20% per turnover leg plus an 18% fee buffer**, equivalent
to 0.236% per leg, with no VIP, maker, BNB or promotional discount. This is above
the current published regular-user [spot fee of 0.10% per leg](https://www.binance.com/en/fee/trading).
The buffer is an explicit assumption, not personal-tax modeling. Original
adverse spread/slippage and tick rounding are also charged. No income is earned
on idle USDT cash.

Returns below are cumulative USDT simulation returns over 1,699 days / 56
calendar months, not annual returns or observed account profits.

| Unchanged signal / execution case | Total return | Annualized return | Maximum closing drawdown |
| --- | ---: | ---: | ---: |
| Primary spot, full extra day of delay | **+62.72%** | **11.03%** | **13.13%** |
| Double modeled costs, same fill day · later one-factor audit | **+52.18%** | See audit | See audit |
| Double modeled costs, two-day delay · registered stress | +67.17% | 11.67% | 10.41% |
| Quadruple modeled costs, three-day delay · registered extreme | +47.18% | 8.66% | 13.99% |
| Quadruple modeled costs, same fill day · later one-factor audit | +33.53% | See audit | See audit |
| Always-long matched volatility-budget control, primary costs | **+119.10%** | **18.35%** | **23.37%** |
| Cash control | 0% | 0% | 0% |

Delay can help or hurt individual trades. The higher two-day return did not
replace the one-day primary. Separate same-day cost audits avoid confusing a
fortunate fill delay with cost robustness. Both are post-primary diagnostics,
not independent confirmations or a parameter-selection process.

The matched always-long control earned more and had a larger drawdown. The
paired excess-return lower bound is negative. This candidate establishes
conditional historical absolute-profit evidence, **not predictive outperformance
over passive exposure**. Its average invested weight was about 45.7%, versus
79.1% for the matched volatility-sized long control.

Primary calendar returns were −4.63% in the partial 2021 window, −3.14% in 2022,
+10.99% in 2023, +29.53% in 2024 and +22.54% in 2025. There were 22 completed
position cycles and seven profitable cycles. Partial-exit fragments are not
independent trades or a signal win rate. This result does not imply that each
year or each market condition is profitable.

## Statistical scope and sensitivity

The protocol froze the execution change, original signal, fee assumptions,
controls and qualification before evaluating the spot cash-account outputs.
No signal threshold, horizon or chosen direction was fitted or changed to
obtain the outcome. The previously observed price history is still reused
research, and the economic-contract choice followed earlier study results.
Within-test confidence intervals do not erase that selection bias.

All eleven registered checks passed: sufficient months and context for both
assets; no missing held intervals; positive returns in all three registered
cases; positive base and double-cost-delay block lower bounds; declared
drawdown limits; positive years in at least 60% of calendar periods; nonnegative
cash; and lot/account reconciliation.

A separate declared block-length audit reported all tested block sizes. Below
are 95% lower estimates of mean monthly **log** return, in percent per month:

| Case | 1-month blocks | 3-month blocks | 6-month blocks | 12-month blocks |
| --- | ---: | ---: | ---: | ---: |
| Primary | +0.2120% | +0.2059% | +0.2068% | +0.1275% |
| Double costs, same day | +0.0907% | +0.0922% | +0.0957% | +0.0138% |
| Double costs, two-day delay | +0.2561% | +0.2571% | +0.2474% | +0.1768% |
| Quadruple costs, three-day delay | +0.0599% | +0.0332% | +0.0022% | **−0.0792%** |
| Quadruple costs, same day | **−0.1547%** | **−0.1526%** | **−0.1532%** | **−0.2188%** |

The main gate used 4,000 resamples; this sensitivity audit used 5,000, explaining
small Monte Carlo differences at the same block size. Base and double-cost
evidence stays positive across these block sizes. Quadruple-cost statistical
evidence is fragile or negative, despite cumulative profits. No favorable block
size was selected to overwrite the original gate.

The estimates assume historical return blocks are informative. Nonstationarity,
unobserved execution conditions and previous strategy searches limit their use
as evidence about future returns. These are not next-candle probabilities.

## Limits and verification

The study does not model personal income/capital taxes, withholding, deposits,
withdrawals, custody failure or USDT/USD conversion. Fees are quote-equivalent
simulation charges; actual commission assets and realized fills need account-
specific verification. No after-tax or real-cash profitability is claimed.
Historical spreads and fee/filter schedules are assumptions. The daily-low
diagnostic uses preceding closing peaks, not a reconstructed intraday path.

Five new funded-spot tests plus sixteen relevant portfolio tests passed.
Nine primary/control/scenario paths and 791 related order events reproduced
offline. An independent mark-to-market reconstruction matched the full-notional
cash/inventory ledger within **1.02e−10 USDT**; weighted-entry lots reconciled as
well. No borrowed cash or invented funding income was observed. These order
events are related simulations, not 791 independent trades or broker fills.

Artifacts are under `artifacts/funded-spot-swing-20261102`: `protocol.json`,
`report.json`, `replay-proof.json`, `cost-audit-plan.json`, `cost-audit.json`,
`confidence-audit-plan.json` and `confidence-audit.json`. All case paths are
retained, including less favorable controls and sensitivities. Data reuse stays
isolated from commercial client signal publication under this research protocol.

Protocol checksum:
`5fa60c57353f556898e6356d3075b075d4f9feea541ad5ee8adf36bb5ebc0212`

Report checksum:
`b5e314ee82087689f29d73bdeac7bf805f00872be21a77958dd5f4f2aa8c24d6`

The original [perpetual-cost study](DEFENSIVE_SWING_20261102.md) and its failed
confidence result are preserved. This execution-contract result does not change
that historical record or authorize a Delta futures entry.

## Frozen 2026 extension · challenge failed

After the original results, the exact same signal, sizing, asset universe,
fee/filter assumptions and ledger were applied through **1 November 2026**.
Both assets contributed 305 new complete daily candles. The extension protocol
was recorded before acquiring and scoring those series. Related 2026 prices had
already appeared in other project research and screenshots, so this is a later
period challenge, **not a certified untouched holdout**.

Two account views were fixed in advance. The continuous view carries the
existing positions/cash into 2026, without the artificial end-2025 liquidation
used for the original bounded study. The fresh view starts with 10,000 USDT
cash on 1 January, retains the same pre-existing feature context, and first
acts on its next scheduled weekly decision. Both liquidate at the declared
study end with modeled charges.

| Frozen execution case | 2026 return, continuous account | Fresh 2026 account return | Fresh account maximum closing drawdown |
| --- | ---: | ---: | ---: |
| Primary, one-day delay | +2.48% | **+0.32%** | **11.69%** |
| Double costs, two-day delay | +2.47% | **−0.64%** | **11.81%** |
| Quadruple costs, three-day delay | +2.22% | **−0.97%** | **12.47%** |

The continuous primary total from May 2021 through November 2026 was +67.00%,
with a positive combined monthly block lower estimate. That long cumulative
result masks the weak fresh-account result. All declared views are retained;
the better start state was not selected to represent a new subscriber.

The matched always-long control also lost money in the fresh 2026 view
(−8.84% primary, −9.16% double costs, −8.48% quadruple costs). Losing less than
that control does not satisfy the absolute-profit requirement. No 2026-only
confidence lower bound is reported: 305 days span eleven calendar buckets,
including the partial November bucket, below the frozen twelve-month minimum.

Four of five challenge checks passed: no missing held paths, nonnegative cash,
positive combined base/double-cost lower estimates, and positive combined
cumulative returns. **The required positive 2026 primary and double-cost returns
in both account views failed.** The rule and gate were not changed after this
result. No failed case was replaced by a later variant.

Artifacts: `artifacts/funded-spot-2026-challenge-20261102/protocol.json`,
`inputs.json`, `report.json`, `replay-proof.json`, and all twelve paths.
The offline verification reproduces every path and score, independently checks
the incremental return boundary and cash/mark ledgers, and checks declared
decision delays. It uses no live database or network.
All twelve paths and 1,062 related order events reproduced. The maximum
independent mark-ledger difference was 1.60e−10 USDT. These repeated scenarios
are not independent trades or new evidence of profitability.

Extension protocol checksum:
`b91370fa3540cf229d3dc28a2fe6eccc842a107a619ada2197a2c45ca13c787e`

Extension report checksum:
`e421ab2dd58e55644ade7575d37296b863aa1824abc8af8fdfc59a6797eb7b0d`
