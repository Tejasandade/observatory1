# Candlex multi-strategy historical research · 2 November 2026

**No strategy passed the predeclared exploratory robustness screen. No strategy was promoted.**

The study ran 24 expert configurations plus three selection methods on 305,449 frozen native candles: BTC and PAXG × 1m, 5m, 15m, 1h, 4h and 1d. Three complete execution scenarios produced 972 related portfolio evaluations over eight chronological evaluation folds. Runtime was 231.4 seconds. These are not 972 independent strategies, and overlapping trade paths are not independent evidence.

## Research architecture

Six hypotheses are tested: directional persistence, closed channel breakout, range reversion, failed-break reversal, volatility expansion and trend pullback. Each has 20/60-bar context and a 4/12-bar holding limit. Risk is 1.5 prior ATR, target 2R; total modeled entry cost must not exceed 25% of price risk. These are mathematical baseline hypotheses, not a claim that complexity or SMC terminology creates institutional quality.

Three selectors compare a fixed development-period choice, a rolling choice and a regime-dependent choice. Training uses only resolved/observed outcomes before each fold, with crossing labels purged and a boundary embargo. The regime distinguishes trending/ranging and normal/high volatility from completed bars. A selector has its own portfolio and can remain flat. It never chooses trades using subsequent performance.

The first 40% supplies initial development context. The remaining 60% is evaluated in eight chronological folds. These dates were already inspected in prior project research, so this is exploratory walk-forward evidence, not a newly untouched holdout. A model must not be declared reliable because it is the maximum among many retrospectively ranked results.

## Native-history results

The table shows each cohort’s highest mean among models with at least 30 admissions. **This ranking uses the evaluation results; it is a diagnostic, not an implementable ex-ante selection.** Unknown paths receive an assumed −1R charge in these descriptive sensitivities; that charge is not a guaranteed worst-case loss through a gap.

| Market | Frame | Retrospective best eligible diagnostic | Admissions | Mean net R incl. unknown charge | Double-cost rerun | Positive folds |
|---|---|---|---:|---:|---:|---:|
| PAXGUSD | 1m | Fewer than 30 admissions in every model | — | — | — | — |
| PAXGUSD | 5m | failed_break-l60-h12 | 622 | -0.121 | -0.095 | 1/8 |
| PAXGUSD | 15m | range_reversion-l20-h12 | 846 | -0.047 | -0.135 | 3/8 |
| PAXGUSD | 1h | trend_pullback-l60-h12 | 84 | +0.068 | -0.017 | 5/8 |
| PAXGUSD | 4h | breakout-l60-h4 | 31 | +0.492 | +0.440 | 7/8 |
| PAXGUSD | 1d | Fewer than 30 admissions in every model | — | — | — | — |
| BTCUSD | 1m | Fewer than 30 admissions in every model | — | — | — | — |
| BTCUSD | 5m | trend_pullback-l60-h4 | 49 | -0.106 | — | 2/8 |
| BTCUSD | 15m | trend_pullback-l20-h12 | 618 | -0.130 | -0.228 | 0/8 |
| BTCUSD | 1h | trend-l60-h12 | 43 | +0.108 | +0.103 | 5/8 |
| BTCUSD | 4h | trend_pullback-l60-h4 | 38 | -0.020 | -0.082 | 2/8 |
| BTCUSD | 1d | volatility_expansion-l60-h4 | 31 | +0.298 | +0.249 | 6/8 |

Short-horizon price-only entries mostly fail after realistic cost allowances. PAXG 4h breakouts are a small positive recent-period lead; PAXG 1h pullbacks are weak and lose when costs double. The adaptive selectors did not establish a broad profitable edge. Most remained flat; their admitted cases were also negative in aggregate.

| Adaptive regime selector | Admissions | Mean net R incl. unknown charge |
|---|---:|---:|
| PAXGUSD 1m | 0 | — |
| PAXGUSD 5m | 0 | — |
| PAXGUSD 15m | 0 | — |
| PAXGUSD 1h | 30 | -0.018 |
| PAXGUSD 4h | 0 | — |
| PAXGUSD 1d | 0 | — |
| BTCUSD 1m | 0 | — |
| BTCUSD 5m | 10 | -0.148 |
| BTCUSD 15m | 0 | — |
| BTCUSD 1h | 0 | — |
| BTCUSD 4h | 0 | — |
| BTCUSD 1d | 0 | — |

## Earlier-period challenge using newly acquired public history

Before fetching the earlier data, two primary leads and four comparators were fixed. The public Binance market-data API supplied PAXGUSDT spot 4h prices for 2021–2025 and BTCUSDT spot daily prices for 2018–2025. Exactly 13,872 complete candles were retained. Six shortened provider intervals were preserved in raw responses and excluded as gaps. The first import attempt stopped on shortened intervals before any strategy outcomes; its failed protocol and response remain preserved. The corrected acquisition rule is documented in the v2 protocol; strategy parameters were not changed.

**This is a cross-venue, earlier-period stress test.** USD/USDT and spot/perpetual basis differ. Short positions, Delta costs and funding are hypothetical on these spot prices; historical borrowing/fills are not verified. Prior price exposure is not fully audited, so the period is not certified untouched. The source and results remain isolated research; no model or signal from this feed is exported to the production client engine.

| Primary frozen lead | Admissions | Mean net R | Double cost | Delay + adverse funding | Adjusted lower mean R |
|---|---:|---:|---:|---:|---:|
| PAXGUSDT 4h · breakout-l60-h4 | 312 | -0.033 | -0.089 | -0.155 | -0.156 |
| BTCUSDT 1d · volatility_expansion-l60-h4 | 108 | +0.054 | +0.077 | +0.077 | -0.183 |

The PAXG breakout lead failed this broader price-history challenge: its 60-bar version lost in each year from 2021 through 2024, then gained in 2025. The shorter comparison showed the same pattern. This is evidence of dependence on the recent market regime, not a strategy for every condition. The BTC daily expansion lead has a small positive average, but its adjusted lower bound remains negative and performance is uneven across years. None is established as reliable or profitable.

## Execution model and evidence limits

Entries use the next native open after a completed signal; the delayed scenario waits one additional bar. Spread/slippage are charged adversely on both sides, with tick rounding. Both-notional-leg taker/GST fees are floored by the existing declared cost allowance (PAXG 1.25 price units, BTC 120); this prevents a historical lower price from silently receiving cheaper costs. Current fee/GST assumptions are scenarios, not verified historical schedules. Stops that gap receive the worse opening fill. Candles touching both exit barriers and missing/boundary paths remain unknown; they do not become invented wins.

The double-cost scenario and the one-extra-bar/adverse-funding scenario rerun entire independent portfolios, including qualification and selection. A stressed average can improve when higher costs reject losing trades; it is not a same-trade execution improvement. Funding stress charges five adverse basis points per commenced eight-hour holding block, not observed funding payments. R uses frozen modeled risk plus the cost allowance, not an account percentage or a cash return.

The approximate week-cluster normal bound adjusts for 324 native-history model/cohort trials (six separately fixed transfer comparisons). It is a screening diagnostic, not a formal universal guarantee, and does not erase the project’s previous historical searches. All unsuccessful configurations, folds and paths are retained. No thresholds were relaxed after seeing outcomes.

## What this changes next

1. Historical research now runs quickly and can reject weak hypotheses before waiting for prospective trades. The current independent PAXG 15m candidate remains a separate fixed experiment, not relabelled as this new strategy.
2. Do not deploy the new PAXG breakout simply because its recent chart looks strong; the earlier-period challenge contradicted broad robustness.
3. A useful quant engine must estimate conditional net returns, use market-state and execution information, allocate limited risk and abstain when costs dominate. The next research additions should test incremental timestamped funding/basis/OI/flow and event-surprise information against these same price-only controls. The project already contains exploratory studies of some of those inputs; audit/reuse them before another search. Free RSS supplies publication/protection context, not a complete historical actual-versus-consensus surprise dataset.
4. Final selection still needs genuinely independent evidence on the execution venue, observed funding/spreads, and broker fill validation. Backtesting compresses historical evaluation time; it cannot manufacture missing historical execution information or guarantee all-market profitability.

## Verification and artifacts

- Native report: `artifacts/strategy-lab-20261102/study.json`, SHA-bound checksum `c2fcdfc4c957c3bf95ee345eddc1047b20848e3c1e47d7e5e7f7c465001dc043`.
- Full causal replay verified all 972 native portfolio evaluations and 101,942 related recorded paths, including selector fold choices.
- Earlier-period report: `artifacts/strategy-transfer-20261102-v2/study.json`, checksum `418b160fb003837b4afb3a43f4f56052a21ed048e1e3a83cc7e5449bccb25abf`.
- All preserved public responses rebuilt exactly and all 18 transfer portfolios replayed without network access or the live market journal.
- New engine/importer checks and affected input/candidate regressions: 34 passed, with one existing multipart deprecation warning. No production strategy producer files changed; existing reference/candidate protocol checks remain matched.

Primary references: [backtest overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf), [Delta fees](https://www.delta.exchange/fees?tab=trading-fees), [PAXG contract guide](https://prod-landing-page.delta.exchange/futures-guide-pax-gold-token), [Binance public-only API](https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md).
