# Workspace and VPS preparation release — 30 October 2026

The locally testable upgrades are active on the existing Candlex domain. One planned app restart activated backend routes; the existing supervisor and named connector stayed running. Live order execution remains unavailable.

## What changed

| Area | Delivered behavior |
| --- | --- |
| Chart risk | Entry watch includes an account sizing drawer. Drag entry/zone, stop and target to recalculate quantity, cash risk, net reward/R:R, margin and the limiting declared constraint through the existing server risk engine. Account, contract, cost and exposure assumptions save under the signed-in user and selected market. Missing inputs or stale server quotes block sizing. |
| Workspaces | Save/open/update/archive named chart arrangements, including selected chart, tiles/tabs, market/frame, split ratios and analysis settings. Optional symbol, crosshair-time and loaded-time-window links default off. A cursor time maps to the other interval's containing candle; pointer prices are never copied between assets. |
| Saved replay | Save an explicit checkpoint with revealed index, paper trades/ticket, annotations, costs, notes and tags. Resume against server-frozen OHLC, rule version and source checksum. A source revision mismatch refuses a new save rather than silently changing its result. The journal filters descriptive manual replay history; it does not merge it into forward-model evidence. |
| Every chart | Companion panes own replay, paper tickets, A–B MTL selection and depth controllers. A replay can run beside a live pane. Replay drawing edits stay local; live alerts/entry writes are disabled there. Current MTL archive conclusions pause during replay because they are not historical point-in-time evidence. |
| Efficiency | One selected toolbar, bounded history admission in the opt-in compact host profile, shared per-market browser depth reads, cancellation on pane closure and released heatmap caches when tabs are hidden. Returning to a tab reloads recorded depth from the server. Capture and archived history continue. |
| Recovery | External-destination preflight, consistent SQLite/WAL snapshots including known account databases, streamed hash verification and isolated restore. Restores cannot overwrite/activate a live journal. No production data deletion or cold-tier migration was performed. |
| Hosting | Small verified source bundle, pinned runtime-only dependencies, Linux/ARM preflight and systemd compact limits. Research training libraries and a GPU are not required for the current numeric runtime. |

Use **Workspaces** beside the chart layout controls. Open **Entry → Position size & cash risk** to configure declared account assumptions. In replay, use **Save / journal** or the saved-session drawer in the replay dialog. All prices remain chart-native; saved account values require review when balances/positions change.

## Storage and user isolation

`data/workspace.sqlite3` is separate from the market/evidence journal. All record reads/updates are scoped by authenticated username, with optimistic revisions and explicit save actions. Viewer accounts retain server read-only permissions. Names, tags and notes render as text.

Per-user storage budgets are 24 layouts, 8 risk profiles and 50 replay sessions, including archived records. Individual stored replay payloads are bounded to 2 MB before compression; layout/risk records to 48 KB. Archive preserves a record and does not release the lifetime admission budget. Export or update an existing study before reaching that budget; a future retention policy must preserve recovery/evidence requirements. Full report bodies are loaded only when opening a session; journal lists use small summaries. No automatic screenshot or per-mousemove database writes were added.

Replay OHLC/rules/costs are frozen. Captured buy/sell splits are read again from the receipt archive on resume and labelled accordingly; unavailable historical executions remain unavailable. User-authored manual results are explicitly declared replay records, not independently verified fills or model-qualification data.

## Validation and operational evidence

- 92 JavaScript checks passed, including hidden-pane caching, cancellation, scoped tools, separate replay clocks, time links and explicit revision writes.
- 64 backend checks passed together across access, recovery, workspace ownership/revisions, replay, risk, depth history, storage and resource admission. Three additional depth-snapshot checks passed. Thirteen recovery/workspace checks also passed after the final backup-budget guard change.
- Isolated real Chrome checked save/open layout, save/resume checkpoint at the same candle, risk geometry, two/four charts and mobile tabs. It used synthetic prices and a stub backend, not client accounts or live writes. No page errors or unexpected live drawing/trade mutations occurred. The API/domain checks above were independently exercised by backend tests.
- Compact offline smoke check passed six routes using isolated empty storage. This does not measure a populated Linux host.
- The running service was ready, queue zero and capture running after rollout. Resident memory measured about 236 MiB versus an earlier 239 MiB reading. These point samples do not establish peak RAM or attribute a reduction solely to this release.
- Native Windows HTTP checked public login 200 and protected API 401. A Python urllib public probe received a Cloudflare 403; that discrepancy is retained in the evidence, not misreported as a service shutdown. Calibrated application UTC is used when comparing saved receipt clocks, rather than raw Windows wall time.

Evidence: `artifacts/workspace-upgrade-20261030-health.json`, `artifacts/workspace-upgrade-20261030-ui-tests.log`, `artifacts/workspace-upgrade-20261029/render-check.json`, and the isolated rendering screenshots in that directory.

## Pending prerequisites and limits

No VPS is available. ARM64 CPython 3.12 wheel resolution succeeded, but no Linux/ARM binary, production archive restore, reboot or network-interruption test has run on an Oracle host. Docker's daemon remains stopped on the constrained laptop. Do not assume this supports every feature on a 1 GB micro VM. Native MT5 still needs a supported separate Windows collector; the portable Linux service covers Delta feeds.

The verified source bundle is `artifacts/candlex-runtime-20261030-r65.zip` (210 files, about 0.75 MiB), including the backup tools, host/smoke checks and runbooks. It excludes data, account databases, model artifacts and secrets; restore those separately. See `deploy/VPS_MIGRATION.md` and `docs/BACKUP_AND_STORAGE_PLAN_20261029.md`. Current full recovery preflight needs roughly 41 GiB free and D: has roughly 22 GiB, so a full production backup remains refused. No external destination was supplied.

Reliable next-candle direction and a reliable future path are **not established by this release**. No active forecast model or acceptance threshold changed. A registered published-flow input study has a `providers.py` source-hash mismatch; the matching original producer was not found in retained source archives. `scripts/audit_forecast_lineage.py` records that failure without reading outcomes or overriding the gate. Preserve original forward windows and freeze an explicit input/lineage protocol before the next fit. UI arrows, context agreement and this software test suite are not accuracy evidence.
