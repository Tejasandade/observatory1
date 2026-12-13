# Candlex priority work — 28 October 2026

This continues the workspace review. Engineering readiness and forecasting quality are separate results.

## Runtime responsiveness

HTTP parsing, authentication, login and readiness now run separately from the market-runtime event loop. Mutable market work has one owner thread and a bounded 32-request bridge. Cached live snapshots are detached copies, identical initial subscriptions share a read, and their original observation timestamps remain intact. An old snapshot reports a processing delay rather than acquiring a fresh market receipt time. Client cancellation does not cancel an accepted journal write.

Provider packets now use one enclosing SQLite transaction for normalized events/features and their dependent changes. Raw receipts remain committed before normalization. Nested transaction errors roll back the entire packet. The authoritative append-only journal and correction identities remain in place.

In a controlled offline four-pane probe, all 80 HTTP requests succeeded during a 600 ms owner-loop transaction; p50 was 5.45 ms and p95 6.46 ms. This exercises real API/bridge paths with cached synthetic subscriptions, not a production four-chart performance certificate. Some production footprint-history reads still took approximately 1.8–2 seconds in an independent SQL worker during bulk compression. They no longer monopolize the HTTP loop; history reads are not universally instant.

## Startup and recovery

Versioned JSON/gzip checkpoints reconstruct the bounded market projection and replay its journal tail. Checksums, producer fingerprints, sequence anchors, feature identities and deletion/update generations are validated. Missing, corrupt or incompatible checkpoints fall back to full replay. Trade-receipt recovery also uses a journal high-water mark.

On a measured warm rollout, projection restoration took **8.42 seconds**, replaying 16 events, and runtime construction took **29.17 seconds**. The earlier cold run took about five minutes. These are initialization timings, not guaranteed outage durations.

`/status` exposes only minimal readiness. Login remains available while the archive initializes. The supervisor waits for actual capture readiness and distinguishes loading, delayed processing and failure. The login and chart readiness banner retries automatically. Session and origin protections remain enabled. Public Chrome verification returned HTTP 200 for login and ready status, without page errors.

## Lossless storage tier

Seven-day-old raw-message bodies can move to verified gzip blocks inside the same SQLite database. The raw row IDs, original body hashes, source, receipt clocks and foreign keys do not change. Transparent readers reconstruct exact original JSON text. Encoding changes without meaningful savings are skipped. No candle, execution, footprint, depth, client level or forecast issue is deleted by this operation.

Each changed block first receives an independent, hash-verified recovery copy in `backups/raw-body-recovery/`. Recovery publication is immutable and tested with concurrent Windows readers/writers. A source decoder is retained there. Block insertion, references and the resumable cursor commit atomically. Readers cache at most two bounded blocks. Maintenance yields to capture and stops below a 2 GiB disk reserve; existing capture protection still stops before writes below 512 MiB free.

Payload savings, filesystem bytes and SQLite reusable pages are different measurements. The database file does not automatically shrink. No live VACUUM or unverified archive deletion was performed. The final counters and full raw-body checksum verification are in `artifacts/priorities-storage-after.json` and `artifacts/priorities-raw-verification.json`. This reduces storage cost and creates reusable space; retaining unlimited history still requires growing storage or a later external archive tier. Full-database backup remains subject to the existing free-space guard; per-block recovery copies are not represented as a full-database backup.

The bulk pass saved **2,208,474,882 payload bytes**, with about **591 MB of reusable pages** at the measured snapshot. All **4,938,192 raw records** through that verification cursor matched their original hashes, including **4,517,888 cold references**. Separately, all **8,826 committed recovery blocks** checked matched their independent files (about 502 MB). Capture continued during these checks; subsequent maintenance can add more blocks. Verified source backup: `backups/observatory-20261028T165533499891Z` (429 source files).

## Forecast model and evidence

An actual new 96-feature structure/activity model was trained, not a relabelled arrow. It adds confirmed 5m/15m swings, breaks, change-of-character, sweeps, gaps, range position and closed displacement to the native-candle activity model. Prefix prices can measure distance to closed levels but cannot confirm structure. Tests check delayed pivot confirmation, gap rejection, carried-price opens and ambiguous double sweeps.

The candidate used the existing fixed July–October fit/calibration/test partitions and the same literal native candle outcomes. The plan and code fingerprints were saved before scoring. Peak research memory was about **264 MiB**, with one CPU thread. The active model pointer, live execution permissions and registered future-evidence plans were not changed.

Result: at minute four, next-candle accuracy was **45.04%** on 1,894 cases, versus **45.46%** for its matched activity control. Brier error worsened from **0.56779 to 0.57038**. All four checkpoint replacement gates failed. The candidate was rejected. The study is `data/forecast-activity/structure-0bfe06e13dd5a138ec28/`; it is a development diagnostic on already inspected history, not independent validation.

A separate read-only audit of 3,504 issued active-model records passed its integrity checks, with unresolved, restart-reconstructed and missing outcomes excluded. Next-candle hit rates were about 44.9–46.0% by checkpoint; the minute-four frequency baseline was 46.25%. Probability error was lower than its recorded baseline in point estimate. **Reliable next-candle direction and a reliable price path remain unestablished.** Candle colour, forming-candle colour and multi-bar end direction remain separate targets. There is no claimed path-accuracy improvement from this experiment. Aggregate ledger audit was performed after the new candidate was frozen/scored; its later outcomes were not used to tune that candidate.

## Coverage and chart inspection

Every chart now has an on-demand **Coverage** popup showing saved candles, execution receipts, depth samples and collector interruptions for its visible native-interval window. Requests are bounded to 600 candles/96 bins, use a read-only SQL worker with a deadline, and never download data or mutate capture. Filled cells mean stored presence; they do not certify complete exchange history. Empty execution cells mean unavailable observations, not zero trading.

The same popup audits the last inspected closed candle's provider revisions. A secondary Inspector also has an explicit revision-audit action. Requests are pane-scoped, abort on market changes/removal and reject late responses. A production read of a recent PAXG hour found 12 five-minute candles, 2,306 executions, 557 depth samples and two collector interruptions in about 422 ms.

The previously delivered header/history controls, chart tools and SMC/ICT layers remain in place. **Simultaneous independent replay, A–B MTL and depth controllers on secondary panes remain pending architectural work**; their existing Workbench shortcuts still swap the selected market into the shared main workbench. This turn does not claim full pane parity or recover unrecorded historical aggressor sides.

## Verification and remaining work

- Backend checks: 111 selected runtime/storage/security/market tests passed, plus 83 replay/entry/paper/depth/ledger tests. A further storage-rate unit test verifies days-versus-seconds conversion. The existing multipart deprecation warning remains.
- All 73 JavaScript tests passed; final evidence/inspector changes also passed their targeted rerun.
- Isolated Chrome rendered real chart modules against synthetic fixtures at single/two/four-pane and mobile widths with no page errors or horizontal overflow. Header hiding adds 48 px of canvas height. The coverage preview is `artifacts/chart-workspace-20261028/secondary-coverage.png`.
- Recovery snapshots, source backups, production readiness and raw-body verification are separate from the synthetic rendering tests. No authenticated real-client mutations or live orders were performed.

Remaining priorities are full independent advanced-pane controllers, a safely backed-up physical/external archive plan, and a genuinely new predictive information source with fresh per-asset/per-horizon evidence. Repeated tuning on the inspected October test cannot certify reliability. No failed candidate has been promoted just to show a higher confidence number.
