# Version 0.16.1 public login correction — 6 October 2026

The original public sign-in failure occurred upstream of the app. Local owner
login succeeded; rejected public attempts did not reach credential verification.
The gateway returned a plain-text 401 which the old login page misleadingly
reported as incorrect credentials. A separate browser profile, with the operator
completing the emailed PIN, measured only approximately four seconds remaining
on the Quick Tunnel verification cookie, then expiry before app submission.
Evidence: `artifacts/public-login-browser-qa.json`. This is an observation of
this pilot, not a claim that persistent Cloudflare Access has the same behaviour.

The pilot now explicitly selects `gateway_mode: app_login`: Cloudflare carries
HTTPS; Observatory's owner-granted accounts enforce access. Account passphrases
were preserved. This removes the pilot PIN layer and does not provide MFA.
Persistent Cloudflare Access with MFA remains a later deployment requirement.
The launcher still verifies the connector checksum, refuses an occupied port,
requires an enabled owner and starts the app in private mode for the exact URL.
Unknown gateway modes stop startup. Market rules and MT5 identity were unchanged.

Actual public HTTPS verification, using both existing credentials privately:

- Anonymous workspace redirects to login; state, finite live snapshots, chart
  assets and owner page deny access with 401.
- Owner and client both sign in with 200. HTTPS cookies are Secure, HttpOnly,
  SameSite=Strict, host-only and use the `__Host-` prefix.
- Owner management loads. Client management page/API receive 403; cost settings
  remain disabled for the client in the browser.
- Both accounts receive advancing finite snapshots and forming XM candles.
  Quote receipt ages at the checks were 2.21s and 0.011s respectively.
- Actual headless browser sign-in renders 11 chart canvases for each account and
  selects polling. Owner console loads; both sign out successfully.
- No browser JavaScript exceptions or CSP violations. Logout denies subsequent
  data access. Only one active session per account is allowed, so public sign-in
  can sign out an earlier localhost session for the same account.

Evidence: `artifacts/public-pilot-v16_1-qa.json`, `public-owner-v16_1.png`,
`public-client-v16_1.png`. The test used an isolated private browser profile and
did not print passphrases, cookies, MT5 account identity or provider keys.

The login client now distinguishes marked app credential failures from upstream
rejections and unavailable responses; an upstream 401 cannot masquerade as a
wrong app password. All **169 Python tests** and **five Node test files** (seven
reported tests) passed; one upstream multipart deprecation warning remains.
Source archives exclude secrets and browser profiles.
The previous verified source/database snapshots remain available.
