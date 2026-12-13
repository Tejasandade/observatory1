# Pilot 0.19 validation

Changes: chart-only partial calendar summaries, 2,000-row coarse-history requests, automatic higher-interval bootstrap, continued scroll-left paging, bounded earlier browser windows, older captured-flow hydration, visible candles at low footprint zoom, measured activity on footprint selection, adjustable saved pane ratios and maximize/restore.

193 Python tests passed, including new calendar listing-year/gap disclosure and strict research-isolation tests. Existing receipt side and price-cell conservation tests pass. JavaScript display/math/flow checks pass.

Public testing exposed a sparse-feature merge failure: chart-only price pages deliberately contain no analytical feature for some candles. The browser now skips those empty feature entries and preserves the price history on later live polls. A JavaScript regression check covers repeated merges and subsequently admitted real evidence.

Isolated Chrome at 1366, 1920 and 3440 × 1080 verifies seven drawing tools, drag/lock/remove, 31 interval presets, inspector alignment, footprint zoom-out visibility, two/four charts, trusted-pointer divider resizing, maximize/restore, independent native candle-close refresh with viewport preservation, received tick bars and automatic yearly-history display. No uncaught JavaScript errors. Fixture screenshots are synthetic QA data, not market claims.

Public Delta API probes verify native candle starts for PAXG and BTC and daily samples covering 230 / 1,013 rows. Intraday potential slot counts are elapsed-time estimates; intervening history has not been fully audited.

The 14-page client guide was rebuilt, its page count checked and the new history/layout page rendered and visually inspected.

Final ultrawide fixture also injects a busy annual-history response and verifies that the exact same request is retried, rather than advancing past unfilled history. It retains calendar candles after a later state refresh. Market changes cancel scheduled requests from previous generations. Retry backoff remains separate from live capture.

Authenticated public Chrome verification passed at 1920 × 1440 after the pilot restart. PAXG, XM and BTC each return 600 native candles without overflow; market switching resets the price scale. PAXG's one developing calendar year and BTC's four calendar years remain on screen after live polling. The BTC chart contains at least 1,012 daily constituents across its yearly summaries. A provider request near the PAXG listing retrieves 52 minute bars starting 19 February 2026 13:54 UTC. The served PDF requires sign-in and returns successfully after authentication.

The same public check receives fresh PAXG/BTC trades, verifies total = buy + sell + unknown, and finds zero quantity discrepancy between PAXG footprint price cells and their bucket totals. This checks the captured archive's arithmetic, **not** full exchange-tape completeness. Gaps and partial first buckets remain disclosed. No uncaught JavaScript errors. The isolated owner QA session was logged out; client sessions were not used.

Reports: artifacts/public-workbench-v19-1920.json and artifacts/workbench-v19-qa-3440.json. Fixture and actual public chart screenshots were visually inspected. Final temporary pilot address is recorded in artifacts/pilot-status.json; new tunnel starts change that address.
