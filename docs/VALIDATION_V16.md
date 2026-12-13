# Version 0.16 validation — 6 October 2026

Scope: private laptop demo, owner web controls and finite browser live polling.
Market rules, feature versions and execution permissions remain unchanged.

**Historical v0.16 record:** public sign-in subsequently failed at the experimental
Quick Tunnel email gate. Version 0.16.1 replaces that pilot gate with protected
app login over HTTPS and verifies the complete external path. See
`VALIDATION_V16_1.md`; the original gate behaviour below is not the current pilot.

- **169 Python tests passed**; one upstream multipart deprecation warning.
- All four Node suites passed (chart math, chart live, chart zones and new live
  transport). Tests cover non-overlapping requests, discarded responses after
  close, 401 polling termination and retained SSE support.
- Access regressions cover owner-only pages/API; grants, reset, disable, last
  owner protection; audit without credentials; authenticated finite snapshots;
  public/loopback cookie separation and strict Host/Origin checks.
- Isolated headless browser: login, trader restrictions, denied owner mutation,
  session revocation redirect, polling selection, owner table/audit/grant form,
  clearing the password field and sign-out. No JS exceptions or CSP violations.
  Evidence: `artifacts/private-access-v16-qa.json`, `private-owner-v16.png`.
- Official Cloudflare connector 2026.10.0 downloaded and verified against the
  release SHA256; installed binary confirms `--allowed-mail` support.
- Two real grants were created without logging passphrases. Their private
  directory ACL removes inheritance and grants only owner/SYSTEM/administrators.
- Actual temporary tunnel started with exactly the two supplied emails. Anonymous
  requests to `/`, `/api/state`, `/static/app.js` and `/owner` received Cloudflare
  authentication redirects, never market data or backend assets.
- Actual authenticated loopback live snapshots advanced, returned a fresh XM
  quote (~0.37s at the first check) and forming candle; public-origin cookie is
  Secure/host-only. Evidence: `artifacts/pilot-verification.json`.

The owner confirmed passing the external email/PIN gate and reaching Observatory's
login. Authenticated chart updates through that gateway remain an operator check.
API/gateway logic checks and loopback browser tests do not
substitute for that full path. No user mailbox, MT5 account switch or order was
accessed. The pilot retains the selected demo broker CFD semantics.

Version 0.15 source/database backup is preserved. A verified v0.16 source-only
archive contains 127 files; `.tools`, `.secrets`, data and artifacts are excluded.
Initial access-store backup is
in the restricted pilot folder, outside source/market exports. Laptop sleep and
shutdown stop availability/capture; startup backfills available bars, not missed
quote paths. Existing paper continuity/restart rules keep those outcomes unknown.

See `PILOT_DEMO.md` for one-click startup/stop, access management, morning recovery
and the later general Windows VPS migration. This is temporary pilot infrastructure,
not a production 24/7 or tenant-isolation claim.
