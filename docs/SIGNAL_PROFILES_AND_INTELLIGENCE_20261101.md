# Signal controls and market context · 1 November 2026

## Delivered

Private page: /signal-settings. Linked from Telegram settings and the independent entry section.

- Normal mode is the default. It preserves existing confirmation, quote, spread, costs and paper rules.
- Up to 20 account/firm/phase profiles per Candlex login; create, edit, select, remove. No real account or firm template is silently activated.
- Prop overlay: configured daily equity floor (day-start balance/equity minus initial-capital loss allowance), static or declared EOD/intraday trailing total-loss floor, safety reserve, net R:R, cash-risk sizing, quantity rounding, aggregate/correlated open risk, entry/position caps, local sessions and DST-aware reset day, conservative overnight/weekend holding restrictions.
- Manual equity, costs, high-water marks and exposure declarations expire after the configured 30–900 seconds. A reset or changed rules hash requires a new declaration. Stored peaks cannot decrease. The account declaration is not a broker reconciliation.
- Account-specific contract values are required. A Delta PAXG contract is not a prop broker XAUUSD CFD. Cash conversions, lot units and costs must match the actual account currency.
- Admitted prop entry alerts reserve risk/count allowance until the next account declaration. The same source ID is not double counted at candidate and paper-entry stages. Other subscribers and normal mode remain independent. Outcomes from the shared reference paper journal are not hidden.
- New independent Telegram entries are checked at collection and again at delivery. A blocked/stale profile suppresses the new entry. Price watches and informational setup watches remain notifications, not account-qualified entries.
- Account filter is displayed beside shared setup status; the global engine and reference paper journal are not reclassified as funded-account trades.
- Scheduled-news entries and potential holding windows can be blocked by reviewed dated events. Manual events and bounded ICS import are supported. ICS recurrence, floating/all-day and ambiguous DST times are refused. Review freshness is 24 hours. Coverage must reach through the planned maximum hold plus blackout buffer. Importing an official subset never certifies a complete firm calendar. No continuous headline/sentiment/newswire feed is connected.
- Small on-demand 5m/1h Pearson correlations use synchronized completed log returns, at least 30 matched observations, bounded 120-return windows, and stale-data labels. Negative correlation is measured rather than assumed. This is context, not a new probability model or independent vote.
- Profit target and minimum-day fields track declared progress only; they do not certify a passed evaluation.

## Evidence and limits

47 backend tests passed across policy math, reservation budgets, user isolation/CSRF, API validation, Telegram routing/recheck, existing autonomous rules and risk preview. Isolated headless Chrome verified profile save, time controls, prop selection and restoration of Normal mode; screenshot and DOM output are in artifacts/signal-policy-ui-20261101.*. No test touched live user profiles or sent a real test signal.

No improved win rate or prop challenge pass is claimed. Live equity/positions/orders, broker fill protection, prohibited-strategy rules, firm-specific consistency/payout rules and unannounced news are not synchronized/enforced. Actual live orders remain disabled. The planned-hold news check is deliberately conservative: it can reject a trade even if a trader intends to exit sooner. Manual declarations and non-guaranteed stop fills cannot guarantee compliance.

## Next signal research work

Freeze the current cost-aware entry cohorts; compare incremental multi-timeframe, volatility/liquidity, correlation and event filters chronologically with purged boundaries and net expectancy/drawdown/coverage results. Keep untouched holdout periods and per-market/per-horizon reporting. Promote a new signal filter only if it improves evidence outside the selection sample. Do not infer win probability from agreement between correlated inputs.

Additional market shortlist: ETHUSD is the first same-adapter research candidate (Delta India product endpoint checked live on 1 November: perpetual, tick 0.05, contract value 0.01 ETH). No new feed, paper cost profile or signal market was activated in this release. For a future prop broker evaluate EURUSD and the broker's Nasdaq/S&P contracts only after exact symbols, permissions, costs, specifications and data are available. CME NQ/MNQ contracts are not interchangeable with a broker's NAS100 CFD. DXY/rates/macroeconomic reference inputs require suitable licensed/timestamped feeds before signal integration.

Official references checked: https://ftmo.com/en/trading-objectives/ and https://ftmo.com/en/faq/can-i-trade-news/ (rules differ by product/phase/type; no FTMO-specific preset is claimed); https://www.bls.gov/schedule/news_release/empsit.htm ; https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm ; https://docs.delta.exchange/ ; https://www.cmegroup.com/markets/equities/nasdaq/micro-e-mini-nasdaq-100.contractSpecs.html .

Settings use bounded rows on the existing workspace SQLite WAL, not raw tick duplication. Runtime estimates contain no learned hit-rate score or claim that correlations/news alone establish an edge.
