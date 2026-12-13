# Approved upgrade execution — 29 October 2026

User approved all six reviewed improvements and VPS efficiency, especially Oracle Free. The user confirmed no VPS and no external backup destination are currently available. Build/test those capabilities locally; do not provision paid resources or invent deployment/backup success.

## Milestones and acceptance

- [x] Verified source snapshot before changes: `backups/observatory-20261029T173742867518Z` (456 files).
- [x] External-destination backup, preflight, independent verification and isolated restore tooling; sample-data restore tested. Full production snapshot pending a suitable destination.
- [x] Compact portable source deployment, runtime/resource preflight and ARM dependency resolution; no workstation training requirement. Actual Oracle deployment/reboot checks pending a VPS.
- [x] Per-user storage/API for named workspaces, declared risk profiles and saved replay sessions, with authorization, bounded payloads and revision protection.
- [x] Chart-native paper risk card wired to the existing risk engine and selected-chart drag geometry.
- [x] Named layout presets and opt-in symbol, timestamp/crosshair and navigation links; independent mode retained.
- [x] Saved/reopenable manual replay, compact frozen source identity, notes/tags and review analytics; no live mutation from replay.
- [x] Per-pane advanced replay, MTL and recorded-depth controllers, with resource cleanup and scoped clocks.
- [x] Forecast lineage review retains the frozen protocol, reports the source mismatch and changes no active model. See the separate qualification dependency below.
- [x] Appropriate backend/UI tests, isolated Chrome interaction checks, runtime health and measured readiness report.
- [ ] Qualify a replacement forecast with reproducible passing direction and path evidence. This has NOT been achieved; no failed candidate was promoted. The registered published-flow study remains blocked by a collector-source hash mismatch, and its original producer snapshot was not found among retained source archives.
- [ ] Full external production backup/restore rehearsal and actual Linux/Oracle migration, reboot and interruption tests. User prerequisites are not available yet.

## Constraints

- Existing live service/client access must continue; no live order execution.
- Preserve journal/evidence and access controls. No live VACUUM or history deletion before a verified restorable full backup.
- Keep Observatory styling. Features remain accessible through the selected-chart workspace.
- One SQLite writer/app process. Expensive history/research work must be bounded and separate from live collection.
- Linux Delta capture is portable; native MT5 requires a supported separate Windows collector/bridge. Do not claim native MT5 runs on Oracle ARM Linux.
- Primary current Oracle Free Tier page lists 1,500 A1 OCPU-hours and 9,000 GB-hours/month (2 OCPU/12 GB equivalent), while an older Arm page conflicts. Confirm actual tenancy quota before allocation. Always Free capacity/reclamation and 200 GB shared volume limits still matter.

## Local release

Asset revision 65 activated with one planned app restart. Existing supervisor and named Cloudflare connector retained. Runtime returned ready; its queue was zero and capture was running. Public login returned 200 in native Windows HTTP checks; anonymous public/local workspace APIs returned 401. Source recovery snapshot: `backups/observatory-20261029T184541851016Z` (486 files, source-only).

Release notes and evidence: `docs/WORKSPACE_VPS_UPGRADE_20261030.md`. A green software checklist does not certify forecasting accuracy or a VPS deployment.
