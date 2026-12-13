# Fixed defensive swing engine · 2 November 2026

Later work: the separate [fully funded spot implementation](FUNDED_SPOT_SWING_20261102.md)
passed its defined historical absolute-profit checks with the signal unchanged.
Its subsequent unchanged 2026 challenge failed the fresh-account stress check,
so it remains research only. It has a different execution contract and does not
replace the perpetual-cost results or failed confidence gate recorded below.

This attempt produced a **positive, reproducible historical swing candidate**.
With an additional execution allowance on top of fees, its modeled $10,000
account finished at **$13,317.26 (+33.17%)**, with **15.59% maximum closing
drawdown**, from 8 May 2021 through 31 December 2025. The more adverse cost,
delay and carry case finished at **$11,281.65 (+12.82%)**.

These are cumulative hypothetical results, not annual returns, observed broker
profits or a guarantee of future profitability. The fixed statistical profit
gate did **not** pass. The strategy remains an isolated research module; it has
not replaced client entries or enabled broker execution.

## What changed economically

`gold_observatory/defensive_swing.py` implements one new, fixed long/cash rule.
It holds exposure through sustained moves rather than repeatedly opening short
stop/target trades. Completed daily price changes over 63, 126 and 252 days give
equal positive/negative votes. Only positive aggregate participation receives
capital. A 60-day preceding volatility estimate sizes each asset, with a 5%
volatility floor, maximum 60% target per asset and 99.5% gross target. Unused
capital stays in cash with zero assumed interest. Both BTC and PAXG use the same
rule; no asset-specific threshold was fitted.

Rebalancing is weekly, with a five-percentage-point weight buffer. Quantities
are frozen when deciding and executed with a full additional day of delay;
stress uses two or three days. Positions are long only. This is a slow swing
allocation contract, not an intraday entry/stop/target system or a next-candle
prediction. Prop-firm holding restrictions would require separate assessment.

The primary protocol froze one rule, controls, costs and qualification before
the new daily price files were acquired or evaluated. No threshold, horizon or
chosen direction changed after seeing the results. The failed adaptive engine
and all earlier research protocols were preserved.

## Results and controls

Evaluation: **1,699 daily intervals / 56 calendar months**. Initial equity
$10,000. No missing held intervals in the spot-price evaluation.

| Unchanged rule / scenario | Net cumulative return | Annualized return | Maximum closing drawdown |
| --- | ---: | ---: | ---: |
| Primary, frozen current-fee/friction model | +36.27% | +6.87% | 15.18% |
| Double execution cost, original fill day | +34.31% | +6.54% | See audit JSON |
| Additional BTC $120 / PAXG $1.25 round-trip allowance, plus original fees/friction | **+33.17%** | **+6.35%** | **15.59%** |
| Double allowance/fees/friction, two-day delay, annual notional carry doubled to 21.9% | **+12.82%** | **+2.62%** | **15.10%** |
| Always-long control with the same volatility budget, original costs | +45.35% | +8.37% | 30.48% |
| Buffered balanced-long control, original costs | +42.30% | +7.87% | 54.30% |
| Cash control | 0% | 0% | 0% |

The return and drawdown tradeoff matters: the primary earned less than the
volatility-sized always-long control, while approximately halving its closing
drawdown. This does not establish predictive alpha over passive exposure.
Controls and the additional-allowance rows have different cost assumptions;
their returns must not be treated as a matched-cost excess-return comparison.

The primary's 2021 partial year and 2022 lost 5.11% and 4.47%. Its 2023, 2024
and 2025 gained 6.33%, 22.22% and 15.68%. Both assets contributed positive PnL
on that path: PAXG $2,440.03 and BTC $1,186.67. Removing any one year's log-return
contribution still leaves a positive diagnostic total; that calculation is
attribution, not an executable strategy that knew which year to skip.

There were **22 completed position cycles and seven profitable cycles** in the
primary. The 99 partial-exit lot fragments are not 99 independent trades, and
their 62 profitable fragments must not be marketed as a 62.6% signal win rate.
The two assets' cycles can overlap and are not independent trials either.

## Costs and failure boundaries

Every turnover leg pays current frozen taker commission, 18% GST, adverse
spread/slippage and tick rounding. The primary also debits annual notional
carry at 10.95%, valued at each day's high; it never invents funding income.
Carry is an explicit sensitivity, not historical settlement reconstruction.
Current commission, product specifications and sampled spreads are assumptions
about historical execution, not proof those conditions were available then.

The additional allowance audit adds BTC $60 / PAXG $0.625 of adverse price
displacement per turnover leg **in addition** to original costs. It is therefore
more conservative than treating $120 / $1.25 as an all-in round-trip floor.

The two-day-delay result is better than the one-day result, so it was not used
to replace the primary. Fixed post-result diagnostics separated timing from
friction: double costs alone still returned +34.31%; delay alone returned
+48.56%. These timing differences are sensitivity, not additional independent
confirmation. At an adverse **40% annual notional carry**, double-cost testing
lost **28.15%**. The strategy is not robust to arbitrary financing costs.

The daily-low drawdown diagnostic uses preceding closing equity peaks and
simultaneous daily lows as a conservative valuation convention. It does not
reconstruct the actual intraday path or bound every drawdown from an intraday
high. No stop or drawdown cap is guaranteed across market gaps.

## Evidence status

The primary passed 11 of 12 predeclared historical checks. It failed the
requirement for a positive 95% lower monthly log-mean estimate under moving
three-month-block resampling: its lower estimate is **−0.0571% per month**.
The paired excess-return lower estimate versus volatility-sized long exposure
is also negative. Resampling assumes historical blocks are informative and
does not eliminate the selection bias from previous project research.

Some price periods had already been examined by other strategies. A fixed new
rule and new files do not make those periods untouched. This is a useful
profitable historical candidate with explicit limitations, not certified
out-of-sample or forward-account proof.

The public Delta acquisition returned only 255 daily PAXG candles, beginning
19 February 2026, and 1,038 BTC candles, beginning 29 December 2023. A 252-day
context leaves only **two evaluable joint days** through 1 November. No weekly
decision executed there. Those zero-return rows mean **insufficient native
evaluation**, not a successful zero-risk or profitable Delta test. Shortening
the lookback after seeing this would be a new strategy, not validation of this
one.

The long test uses Binance BTCUSDT/PAXGUSDT spot prices with hypothetical Delta
costs. It does not validate USD/USDT basis, Delta perpetual prices, historical
liquidity, collateral conversion, realized funding or broker fills. All derived
results remain in isolated research; no spot-derived model or signal was
published into the client engine.

## Verification and reproduction

- Sixteen relevant tests passed: feature prefix causality, gap resets, missing
  data, delayed frozen execution, cash behavior, position bounds, carry/fee
  allocation, shortened-day quarantine and qualification failures.
- Offline replay reproduced all **24 primary/control paths and 1,001 order
  events** from checksum-verified inputs, without the network or live database.
- An independent cash-plus-inventory reconstruction checked every saved path,
  separately from the derivative mark-to-market and lot accounting. Maximum
  discrepancy was **$8.55e−11**. It detects a deliberately corrupted fill fee.
- No model library or training job is required. Inputs, paths and proofs occupy
  approximately 2 MiB. No server restart or live order/message was needed.
- Candlex local login and public login returned HTTP 200 at verification; a
  browser User-Agent was needed for the public probe.

```powershell
.tools\forecast-research\Scripts\python.exe -m pytest tests/test_defensive_swing.py tests/test_persistent_portfolio.py -q
```

The scripts refuse to overwrite completed research outputs. Use the existing
frozen artifacts for inspection; the registration/runner verifies producer
hashes. A separate new destination is required for a genuinely new acquisition
or experiment. Do not modify the frozen producer and reuse its protocol name.

- `artifacts/defensive-swing-20261102/protocol.json`: primary registration.
- `inputs.json`: saved public request hashes and normalized daily data hashes.
- `report.json`: every primary/control result, including failed gates.
- `replay-proof.json`: complete offline replay proof.
- `audit-plan.json`, `audit.json`: declared timing/cost diagnostics, independent
  ledger and completed-cycle attribution.
- `execution-audit-plan.json`, `execution-audit.json`: additional execution
  allowance tests; post-primary diagnostics, never retuned primary results.
- `equity-and-drawdown.png`: static evidence figure.

Primary protocol checksum:
`be7b29594dcaddc8d241c854cdb625e8fdc8561ecb5da7a109d011f2d87e0094`

Report checksum:
`a8ee3d632b475481dcfe49f2eff0be9ea351624668bd511d8870a97fe960983f`

External specifications: [Delta public candle API](https://docs.delta.exchange/#get-historical-ohlc-candles)
and the frozen product/fee inputs linked by the protocol. Public OHLC records
are market observations, not an account execution ledger.
