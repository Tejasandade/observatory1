# Entry-rule development · 1 November 2026

The next step after the signal settings/intelligence release tests the entry rules themselves. No replacement rule is promoted and no broker execution is enabled.

## What changed

- `simulate_replay` accepts an optional isolated admission policy before the entry bar's extrema are processed. Rejections re-arm future setups; this is a separate complete modeled trade path, not a retrospective subset of the baseline's trades. With no policy, prior behavior is preserved.
- Original sweep geometry is retained separately from the later confirmation candle. A reclaim test measures the original failed break, not an unrelated confirmation-bar wick.
- Three fixed variants: structural confirmation quality; fresh closed higher-frame alignment plus additional-cost/risk <=25%; original sweep >=0.1 ATR plus confirmation body >=60% and additional-cost/risk <=25%. All original geometry, confirmation, spread and minimum net R:R gates still apply.
- `scripts/study_entry_variants.py` uses the checksum-verified existing PAXG/BTC/ETH frozen inputs, sequentially. It records definitions and code hashes before running. It makes no network requests and writes no live database/settings.
- The original baseline is checked trade-for-trade against the previous frozen report: identity, side, family, signal/entry/exit times, outcome, cost R and net R. All 18 cohorts matched exactly.
- Future qualifying live baseline admissions save the three variant verdicts in `context_checks.entry_policy_shadow` and immutable decision evidence. These are observational flags on baseline admissions, not independent variant portfolios or extra alerts. Missing as-of confirmation context fails closed. A later revision or higher-frame event received after confirmation cannot be used.
- Signal results includes full-path policy tables, cost sensitivity and rejection diagnostics. Saved reports require checksum verification, remain under `artifacts`, and show whether the current core code matches their recorded version.

## Frozen findings

Inputs: three assets, six frames each (1m, 5m, 15m, 1h, 4h, 1d), generally 1,800 candles per cohort; some daily histories are shorter. ETH remains isolated research; its live signals/feed are not activated.

Baseline: 106 resolved modeled trades across all cohorts; this pooled number is not evidence of a common edge across assets/frames.

561 rejected next-open attempts:

| Reason | Count |
| --- | ---: |
| Outside the frozen entry band | 280 |
| Net reward/risk below the cost-adjusted minimum | 201 |
| Stop or target behind the modeled entry | 76 |
| Spread above 10% of structural risk | 4 |

The one-minute cohorts admitted no trades. PAXG 1m was rejected mostly for entry geometry/band, while BTC/ETH 1m also had cost-adjusted R:R failures. This is not evidence of a missing feed, nor a reason to weaken the cost gates.

Examples of mixed findings: PAXG 15m sweep variant averaged +2.30R on only two completed trades; PAXG 1h higher-frame variant averaged -0.91R on five. ETH 4h higher-frame variant averaged +1.77R on two. None has 20 development trades, let alone sufficient validation/holdout replication. No variant qualifies for promotion. Positive tiny samples must not be presented as reliable probabilities.

Report: `artifacts/entry-variants-20261101/study.json`, checksum `7235d14014fd43af3864f54409aabfad2189302e17933eb0b526b39a9c7f5273`.

## Limits and next decision

- The reused market periods were already inspected. Within-run 60/20/20 partitions purge crossing outcomes and embargo one bar, but the final partition is not a newly collected independent holdout.
- Historical final-revision candles and current fee/spread/slippage assumptions are not contemporaneous order-book or broker-fill evidence. Ambiguous exits/gaps remain unknown. Current calendar/news cannot be backfilled as known historical context.
- Cost stress holds admitted prices/original price risk fixed, doubles additional costs and adds two extra slippage units. It is sensitivity, not a re-admitted higher-cost portfolio.
- The large number of outside-band attempts suggests investigating confirmation-to-entry timing on a larger frozen dataset, with sub-bar quote coverage where available. Widening chase bands or moving targets after confirmation would change risk and must be a separately declared experiment, not silently introduced.
- Collect prospective policy flags automatically. For the next research study, expand historical coverage in bounded batches, reserve a genuinely unused period, and test one declared entry-timing change. Do not run a large parameter search and call its best reused-period result a validated improvement.

## Verification

90 distinct Python tests passed across entry variants, original autonomous rules, replay, account/prop controls, calendar, results integrity and Telegram regressions. Existing chart-control and trade-ticket JavaScript checks passed. Isolated headless-browser checks confirmed 18 cohort choices, four policy rows, working selector/rejection diagnostics and no page overflow at 390px. No real account imports, orders or test messages were sent during verification.

The change adds no third-party model/dependency, database migration, new collector or continuous training job. It records small bounded verdicts only on actual candidate/paper admission transitions. Original signal rules and user prop profiles remain in force.
