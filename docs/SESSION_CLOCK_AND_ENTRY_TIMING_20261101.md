# Session clock and entry timing · 1 November 2026

## Session display correction

The screenshot was taken on Sunday 1 November. London, New York and Tokyo were on their local weekend, while Sydney had reached early Monday but not its configured 08:00 local opening. No conventional weekday window was active. This is not a BTC/crypto venue-closure indicator.

The old generic `off hours` label is replaced by `weekday windows closed`. Cards distinguish Active, Weekend, Before session and Session ended. Each shows the active/next session's date range and its next opening/closing timestamp in the user's selected UTC/IST and 12/24-hour format. Overnight ranges explicitly include the following date.

The chart Display → Trading sessions labels use the same formatting. Underlying IANA local-time definitions, DST boundaries, candle timestamps and shaded windows are unchanged. Switching clock preferences does not change what is considered an active session. ChartClock now exposes a range formatter and synchronizes preference changes across already-open same-origin tabs via storage events.

The news panel's native headlines and official schedule also follow Candlex's clock. The external TradingView calendar retains its own provider/device clock: its supported widget properties do not expose the required shared timezone/hour-format controls. The panel now labels this explicitly and offers an **Official schedule · Candlex time** view. No unsupported widget parameter, cross-origin scraping or fake synchronization is introduced. Date-only official meeting windows remain labelled as date-only, not exact release times.

At the screenshot's date, the next configured openings in IST were:

| Window | Opening |
| --- | --- |
| Sydney | Monday 2 November, 02:30 AM IST |
| Tokyo | Monday 2 November, 05:30 AM IST |
| London | Monday 2 November, 01:30 PM IST |
| New York | Monday 2 November, 06:30 PM IST |

These are Candlex's defined weekday liquidity windows, not holiday-adjusted exchange trading hours.

## One earlier-entry experiment completed

The replay engine has an optional, internal `structure_close` confirmation mode. It is not accepted through ReplayInput, is never applied to client theses, and does not alter live AutonomousEngine behavior.

The sole hypothesis is earlier structural confirmation:

- Failed-break reclaim: qualify at the completed reclaim candle.
- Break/retest: qualify at the completed held directional retest candle.
- Directional pullback: retain the original later-close confirmation.
- Model a fill only at the following open. Original structural stop and target are retained. The 0.35 ATR chase width is retained but anchored at the earlier confirmation close. Fees, spread, slippage and minimum net R:R are unchanged. The earlier mode also enforces the existing live minimum three-tick risk distance.

Definitions and code hashes were saved before the run. Both modes were rerun as complete separate trade paths across the 18 existing PAXG/BTC/ETH cohorts. All original baseline trade identities, timestamps, outcomes, cost R and net R reproduced exactly. Each mode has chronological 60/20/20 partitions, crossing outcomes purged and a one-bar embargo. The market periods were previously inspected; they are not a new independent holdout.

The earlier mode generated 341 resolved modeled trades, versus 106 for the original mode. More entries were not a consistent net improvement. Examples:

| Cohort | Original resolved / mean net R | Earlier resolved / mean net R |
| --- | --- | --- |
| PAXG 5m | 6 / +0.163 | 19 / +0.053 |
| PAXG 15m | 12 / -0.053 | 26 / -0.631 |
| BTC 1h | 11 / -0.632 | 34 / -0.083 |
| BTC 4h | 8 / -0.339 | 34 / -0.495 |
| ETH 4h | 10 / +0.412 | 27 / -0.047 |

Some cohorts improved, but many remained negative and some drawdowns increased substantially. No variant was promoted. The current live confirmation rules, account protections, paper settings and Telegram routing remain in force.

Each cohort also has descriptive session slices using disjoint active-window combinations (for example London + New York). Overlaps never double-count a trade. Those slices are not selected session filters or claims of an independent liquidity edge.

Signal results includes the new timing table and session breakdown. Saved-report loading verifies checksums and current code lineage; old reports remain intact. Report: `artifacts/entry-timing-20261101/study.json`, checksum `c301dd5dc34dff98867af2efb24ed74fd4d8324173080605bf71d1980ca09052`.

## Verification

100 distinct Python tests passed across the touched replay/research paths and existing account, news, risk and Telegram controls. Clock/session JavaScript checks passed for UTC/IST, all four clock combinations, DST, weekend transitions and date rollover. The real UI was checked in a separate offline app with a temporary SQLite fixture and isolated browser profile: all four formats, actual cross-tab Settings synchronization, correct next Sydney/New York openings, mobile width and all 18 timing result cohorts passed with no browser exceptions.

No real broker account, order or test Telegram message was used. Research stayed sequential and bounded; it added no live collector, model training process or large dataset download.
