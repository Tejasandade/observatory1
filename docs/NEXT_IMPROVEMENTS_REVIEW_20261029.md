# Next improvements review — 29 October 2026

This is an assessment of the current implementation, not another feature rollout. It uses source inspection, existing study reports and current runtime/storage readings. No production behaviour, model, Windows setting or data record was changed for this review.

## Current findings

- Local readiness is ready, the runtime queue is zero and the pilot supervisor reports running. These are point-in-time observations, not an uptime certificate.
- Available RAM was about 780 MB at the check; the laptop remains constrained despite the recent browser-cache and hidden-pane improvements. The reading alone does not measure savings from those changes.
- `data/observatory.sqlite3` is 18.79 GiB, with 21.90 GiB free on D:. The current full-backup space guard requires about 38.58 GiB free for this largest database. A full backup on this drive would currently be refused. Source-only snapshots and raw-block recovery files serve different purposes and do not establish a complete database restore.
- The new selected-chart toolbar and full-size tab mode are implemented. Grid preferences save one browser-local arrangement; named workspaces and linked crosshairs/time ranges are not implemented.
- The account/contract risk-preview backend exists at `/api/quant/risk-preview`, but the chart UI does not call it. Chart position tools show geometry and R:R rather than a complete quantity/risk preview.
- Replay retains manual trades and the current session in browser memory. It saves cost preferences and supports JSON export, but there is no integrated saved-session list or resume/import endpoint.
- Forward paper analytics already calculate basic R statistics, drawdown and profit factor. The next journal work should extend these existing calculations rather than create another competing paper engine.
- Secondary panes still use Workbench promotion for advanced replay, A–B MTL and resting-depth views. They do not own fully independent advanced controllers.
- Issued-model audits and recent development studies still do not establish reliable next-candle direction or a reliable future path. The latest economic classifier also failed its selected-call test. More confident UI labels would not resolve that finding.

## Recommended order

### 1. Data protection and continuous collection

First close the full-backup/restore gap. Support a verified backup on another drive or an approved external destination, then test restoration in an isolated instance. Design a transparent cold archive with a defined local storage budget, without deleting research evidence or client records. Existing raw compression and reusable SQLite pages remain useful but do not cap indefinite history growth.

Continuous collection on an always-on host is the next operational step when hosting is decided. Preserve the public domain, authentication, journals and existing recovery checks. A public tunnel still depends on a healthy connector: [Cloudflare error 1033 documentation](https://developers.cloudflare.com/support/troubleshooting/http-status-codes/cloudflare-1xxx-errors/error-1033/).

Done means: an independently verified restorable snapshot, recorded recovery instructions, bounded local storage, and a measured restore test. No live VACUUM or automatic history deletion should substitute for this work.

### 2. A chart-native paper risk card

Connect the existing risk-preview calculation to the position drawing/entry workflow. Configure a user-specific paper account and verified per-asset contract rules once. Drag entry, stop and target on the chart to update quantity, maximum-loss scenario, fees, net R:R and the limiting constraint. Keep declared equity/cost assumptions distinct from synchronized broker account state.

The current backend requires all account/policy/contract fields to be configured. The UI should make setup progressive and understandable, and retain explicit blocked reasons when a required value is missing. This remains planning and paper research; it does not authorize live orders.

Done means: dragging updates the preview without typing prices again, all calculations follow the selected chart and contract, account preferences are isolated by user, and replay/live planning stay separate.

### 3. Named, optionally linked chart workspaces

Add named presets such as scalp, intraday and swing, retaining the client's chosen symbols, intervals, overlays and split ratios. Provide separate optional links for symbol, time-range navigation and crosshair time. Price coordinates must remain specific to each instrument. Different-interval candles must not be treated as interchangeable observations.

Extend the existing grid preferences; do not duplicate the renderer. Preserve independent mode as the default. Replay-linked navigation must respect the revealed cutoff and cannot reveal future bars in another pane.

Done means: save/load/rename a workspace, explicit link-state controls, predictable timestamp alignment, retained chart settings, and no market-scope changes caused by a cursor movement.

### 4. Saved replay sessions and a useful review journal

Persist manual replay trades, revealed position, annotations, declared costs and data/rule identities under the signed-in user. Offer resume, duplicate and export. Record compact chart state at a decision; make screenshots optional and storage-budgeted.

Extend existing paper statistics with setup tags, notes and breakdowns by asset, frame and session. Keep paper/live-issued/replay cohorts separate, exclude unknown and ambiguous outcomes explicitly, and preserve the cost scenario used when each decision was recorded. Revised source data or rule changes should be detected rather than silently rewriting a saved result.

Done means: a refresh cannot lose an intentionally saved session, a user can resume the same revealed point, and analytics can trace every result back to its scenario and source identity.

### 5. Complete advanced tools on secondary panes

Give each pane its own replay clock, MTL selection and depth controller so advanced work does not require swapping markets into the shared workbench. Start with one controller at a time and retain resource budgets, cancellation and cleanup. Earlier deferred implementations can be reviewed as development material; their existence is not a reason to deploy them without current integration checks.

Done means: one pane can replay while another remains live, independent A–B selections do not overwrite each other, replay cannot submit live drawing/alert/order mutations, and closing a pane releases all of its jobs and caches.

### 6. Forecast improvement from new information and fresh evidence

The recent native-price and economic-flow results show that implementation complexity has not produced reliable direction. The next experiment needs correctly identified, sufficiently continuous execution/book/reference inputs, collector health used for admission rather than spurious economic predictors, and a new frozen evaluation period. Availability must be assessed before assigning training/calibration/test dates.

Evaluate own-open candle colour, return relative to the issue mark and multi-close path as separate targets. Require improvements against matched simple controls, proper probability/path scores, useful call coverage and per-asset/per-horizon evidence. Keep the existing model acceptance rules and prospective registrations intact. A concise coverage/evidence view can explain readiness, but it is not a model upgrade itself.

Done means: a reproducible accepted study and guarded publication for the asset/frame that actually passed. Passing one case does not certify all 101 chart intervals or another asset.

## Source evidence

- Grid preferences and independent crosshairs: `gold_observatory/static/chart-grid.js`.
- Existing risk engine and endpoint: `gold_observatory/risk_preview.py`, `gold_observatory/app.py`.
- Replay persistence/export: `gold_observatory/static/replay-workbench.js`.
- Existing paper analytics: `gold_observatory/performance.py`, `gold_observatory/static/research-desk.js`.
- Backup guard and current retention: `scripts/backup.py`, `gold_observatory/storage_health.py`, `docs/PRIORITY_WORK_20261028.md`.
- Current forecast evidence: `docs/FORECAST_DIRECTION_MODEL_20261029.md`, `docs/FORECAST_GOAL_PROGRESS_20261029.md`.

For visible client benefit, the next product feature should be the risk card, followed by linked presets and saved replay. The backup/restore requirement should be resolved before a database migration or another substantial storage change.
