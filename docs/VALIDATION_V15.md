# Version 0.15 validation — 5 October 2026

Scope: optional owner-managed access for one private workspace. Market feature
and independent entry model versions/rules remain unchanged. No public hosting,
provider account, purchase, client grant, MT5 account switch or order occurred.
The current operator workstation remains local mode; private mode was exercised
on isolated offline test instances with temporary QA accounts only.

## Verification

- Full Python suite: **160 passed**, one upstream multipart deprecation warning.
- After the final chart CSP and malformed-identity changes: **45 passed** in
  access/core regression tests, including two added regressions.
- All three Node chart suites pass; new session/login and modified application
  scripts pass syntax checks.
- API tests cover unauthenticated workspace/assets/stream denial, no registration,
  host and required origin checks, bounded actual chunked bodies, hashed credentials
  and session tokens, secure cookies, owner/trader/viewer permissions, write
  allowlists, expiry/clock rollback, persistent login limits, password resets,
  disabled users, last-owner protection and mid-stream session revocation.
- Forged Cloudflare/forwarded identity headers do not authenticate a request.
  Login validation never reflects credentials back into error responses. Invalid
  usernames cannot alias any grantable account name.
- Isolated headless browser QA verifies the real login form, browser-origin
  handling, trader-disabled cost controls, forbidden administrative write,
  live-session revocation redirect, owner controls and sign-out. The local offline
  chart renders 11 canvases. No JavaScript exceptions or CSP violations remain.
  It does not interact with the user's browser or persist synthetic market plans.
- Browser QA found a pre-existing incompatibility between strict CSS policy and
  the bundled chart's injected attribution-logo stylesheet. Only that exact
  SHA-256 stylesheet hash is allowlisted; arbitrary inline CSS/script remains
  disabled. A regression verifies the hash against the bundled renderer.

Evidence: `artifacts/private-access-v15-qa.json`,
`artifacts/private-login-v15.png`, `artifacts/check-private-access.py`.
The temporary QA access database/browser profile contains test-only sessions;
it is not a production account store.

## Remaining delivery work

The owner still needs to establish a domain and Cloudflare account. Persistent
tunnel, exact-email gateway policies, MFA, connector token validation, client
account grants, actual external streaming/roles/revocation and recovery checks
are not complete. The supplied tunnel YAML is an unexecuted review template.
Private HTTP is only for loopback QA; remote access requires an exact HTTPS
origin. Do not expose the default local workstation mode.

One instance has one private workspace shared by its invited users. Separate
instances/databases are required for unrelated clients until real tenant
isolation exists. A session limit is not device identity or a guarantee against
credential/screenshot sharing. Password-based application access is not MFA;
gateway MFA is required for delivery. Secure private-directory ACLs, provider
data display entitlements, backups and operator-only control-plane access still
need deployment verification.

MT5 stays the selected pinned demo collector. Portable terminal discovery,
verified broker session/DST handling and remote collector ingestion remain
upcoming work, alongside forward research and decision replay. Access controls
do not establish forecast calibration, statistical edge or broker execution.
