# Reliability release · 1 November 2026

This release improves operational and decision consistency. It does not establish a profitable trading strategy or reliable next-candle accuracy. Live broker execution remains disabled.

## Implemented behavior

The chart's independent-entry cards and independent-entry Telegram notifications now use `SignalDecisions`. The assessment checks the exact assessed quote's market and receipt times, post-confirmation ordering, entry expiry, frozen entry band, stop/target geometry, verified tick grid, spread relative to risk, explicit costs, current minimum net reward/risk, runtime availability and the subscriber's account policy. A newer quote is never substituted into an old queued message.

An eligible paper setup, a conditional watch, an account block and a reference paper path have distinct labels. Current account restrictions do not rewrite the historical entry of a reference simulation. Forecast direction remains advisory rather than an unvalidated vote that changes entry permission. The existing outlook comparison still explains differing target windows.

Account reads do not reserve risk or write audit rows. Notification admission reserves declared prop-account budgets atomically through the existing reservation mechanism. Admission and delivery assessments retain their decision key, evidence identity, source identity and account revision in a bounded workspace audit: 1,000 rows per user and 10,000 overall. The self-only API never exposes another user's audit.

The UI expires cached eligibility, counts network transit conservatively, clears approvals after fetch failure, refreshes while the panel is visible and stops polling in background tabs. Existing expanded setup details survive updates. Queued paper admissions older than five seconds become explicitly delayed status reports; price watches and subsequent outcomes keep their informational purpose.

## Operational view

`/reliability` is available through Settings, Signal results and Data health. It displays detached runtime health, strict execution-market quote ages, clock status, capture queue, database-drive headroom, local processing gaps, per-user notification decisions and the separate strategy-validation status.

`/api/reliability` reads the published health snapshot without waiting on the market actor. The outage test blocks that actor and verifies that the diagnostic route still responds. Old published assessments cannot acquire fresh quote eligibility just because the HTTP response has a new timestamp.

Processing-gap counters describe heartbeat gaps over five seconds in the current process. They are not public internet uptime, a persistent SLA or proof of uninterrupted market capture. Windows sleep, local network loss and provider session closures remain external constraints.

Recovery remains incomplete: verified local archives and restore tools exist, but no current full off-machine journal restore has been demonstrated. Source-only snapshots do not recover journal history. No database history was deleted in this release.

## Fixed validation protocol

`artifacts/reliability/forward-plan.json` was registered before including future paper admissions. The boundary is journal sequence **17,445**; its checksum is **102810ffb2b2a31e98f51e496cea4aba9a2d425b0ce8d40d9e48ce9af7619dfc**.

The protocol fixes the current engine, ingestion, clock, account-check and validation code hashes plus each configured market's cost-profile identity. New admissions retain their running code identity. Previously inspected historical studies and admissions at or before the boundary cannot satisfy this gate. New settings or code versions cannot be silently pooled into the registered candidate.

Each market/timeframe/family/cost-profile cohort must independently meet the predeclared requirements: a closed 30-day entry window, 200 resolved paths, 20 distinct UTC entry days, at least 95% resolution coverage, a positive lower day-clustered net-expectancy bound and positive mean results under doubled additional costs. Open and interrupted paths stay in coverage. The bootstrap uses 10,000 seeded day-cluster resamples with Bonferroni adjustment for the predeclared 54 market/frame/family combinations. This approximate interval does not eliminate cross-day dependence or regime risk.

These requirements are research filters, not a financial guarantee. There is no automatic strategy promotion, order connection or claim that a passed paper gate certifies broker fills. The registered protocol does not require a continuously open browser; capture still needs a running host. An independently reserved, genuinely uninspected historical dataset can support a faster separate batch study, but already inspected periods cannot be renamed an untouched holdout.

## Verification and deployment

Python tests cover stale/future/pre-confirmation quotes, invalid geometry, account isolation and atomic reservation budgets, queued notification aging, private route access, fixed validation boundaries, code/cost identity, interrupted-path coverage and diagnostics during an actor stall. Existing engine, Telegram, access, resource-budget and news/session tests were included.

JavaScript checks cover delayed-response expiry, an in-flight refresh retaining the old assessment's age, unavailable account checks, background polling, card escaping and the distinct reference-paper label. Isolated real-browser QA at 1440px and 390px verifies the reliability view, chart link, details preservation and zero browser exceptions. Proof: `artifacts/reliability-browser-20261101.json` and desktop/mobile screenshots.

The workspace database has a checked 32 KiB pre-migration recovery snapshot in `backups/reliability-release-20261101/workspace-before.sqlite3`. Existing source archives are retained. Deployment restarts only the application under its existing supervisor; the named tunnel stays running.

## Remaining evidence and infrastructure work

- No established forecasting or independent-entry edge; research evidence must mature without changing the registered candidate after observing its results.
- No broker-verified account synchronization, actual fill/slippage evidence or independently validated prop-firm compliance.
- Automatic news coverage remains partial. The configured news protection still requires reviewed coverage and blocks when required inputs are incomplete.
- Always-on hosting and a full independent backup destination remain unavailable. Laptop-hosted availability cannot be certified as continuous.

These are explicit release limits. Operational readiness, account eligibility and trading expectancy are different claims.
