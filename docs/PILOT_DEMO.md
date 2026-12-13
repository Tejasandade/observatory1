# Private client pilot — version 0.16.1

The backend, market collectors and research archives stay on the owner's Windows
laptop. The client receives a temporary HTTPS link and a trader account. No source
folder, provider keys, MT5 credentials or administrative access are delivered.

## The prepared pilot

- Cloudflare Quick Tunnel provides HTTPS transport. Visitors sign in directly
  with their owner-granted Observatory username/passphrase. There is no public
  registration. The login page is public; market data, chart code and management
  routes require a valid application session. This pilot does not provide MFA.
  The two contacts in the private configuration are not an active email gate.
- The owner account can manage users at `/owner`: grant, reset, sign out sessions,
  disable access and inspect recent audit events. A trader can edit drawings,
  levels and theses; cost/paper settings and user management remain owner-only.
- One active application session per account, eight-hour absolute expiry. New
  login/reset/revocation removes old sessions. This is not a guarantee against
  sharing credentials, screens or screenshots.
- All application data APIs and assets require a session. App cookies are
  HttpOnly, SameSite=Strict and Secure/host-only at the public HTTPS hostname.
  Writes require the exact matching Origin. The optional local owner view is
  authenticated too, with a separate loopback cookie and exact local Origin.
- Quick Tunnels do not support SSE. The browser instead requests a finite live
  snapshot approximately one second after the previous response. Requests never
  overlap; network latency and collector cadence still apply. The collectors
  keep receiving/storing observations independently of browser polling.
- The installed Cloudflare executable is matched against its official release
  SHA256 before every pilot start. No tunnel starts toward an occupied origin
  port. The application starts only in private mode for the returned exact URL.
- Private files under `.secrets/pilot` have inheritance removed and Windows ACLs
  restricted to the current owner, SYSTEM and local administrators. The initial
  handoff file contains plaintext passphrases inside that restricted directory;
  it is neither served by the app nor included in source archives. Keep it private.

## First client demonstration

1. On the owner laptop, keep the selected XM demo MT5 terminal connected.
2. Run `Start-Pilot.cmd`. On a new installation the owner first runs the reviewed
   `scripts/install-cloudflared.ps1` and `scripts/prepare-pilot.ps1` with the two
   exact invited emails. Setup refuses to overwrite existing pilot grants.
3. Wait for `artifacts/pilot-status.json` to say `running`. Initial archive replay
   may take a few minutes. Open `artifacts/pilot-link.html` for the current URL.
4. Read `.secrets/pilot/credentials.txt` locally. Send the client ONLY the current
   URL, username `client` and its own initial passphrase, through a private channel.
   Never share the entire handoff file or the owner's passphrase.
5. Client: Observatory sign-in, without an email/PIN step. Check the source label,
   quote age and forming candle. XM is the owner's demo broker CFD feed, not the
   client's execution feed or COMEX. Experimental entry tests have no proven edge.
6. Owner: sign in locally at `http://127.0.0.1:8765/` as `owner`, or remotely through
   the public HTTPS link. Use **Manage access**. Logging in again as the same user on a
   second origin/browser revokes the prior application session by design.
7. Use `Stop-Pilot.cmd` to close public access. It stops only identified pilot/app
   processes and read-only collector children; it does not stop MT5 or delete data.

Resetting credentials in the owner page does not rewrite the initial handoff file.
Disabled users need an explicit reset to re-enable them. The last enabled owner
cannot be disabled/demoted. CLI access remains operator recovery:

```powershell
python -m gold_observatory access reset owner --role owner --database .secrets/pilot/access.sqlite3
```

The current private configuration selects `gateway_mode: app_login`. Grant or
disable accounts in **Manage access** to control this pilot. The optional legacy
`cloudflare_email` mode requires its separate email allowlist but is not the
tested delivery mode: its short-lived verification cookie prevented public
sign-in on this machine. Unknown gateway modes fail closed. Do not enable an
unauthenticated app behind either mode.

## Sleep, shutdown and morning restart

When Windows sleeps/shuts down, the client cannot reach the application and
collection stops. There is no 24/7 availability from a sleeping laptop. Closing
the lid may sleep Windows depending on its power settings; the app does not alter
those settings. Keep it awake and online for the scheduled demonstration.

The database, drawings, theses and journal remain on disk. On a full morning
restart, connect the same MT5 demo terminal and double-click `Start-Pilot.cmd`.
The collector verifies its pinned demo/server/symbol, reconnects and requests
available broker bar history. Each new Quick Tunnel gets a new URL: use the new
link in `pilot-link.html`, and share that new link when necessary. After ordinary
sleep the old processes may reconnect, but the current status/link and market
freshness must be checked; restart the pilot if they do not recover.

Bar history does not recover missing intrabar quotes, broker depth or the actual
path through hypothetical entries/stops/targets. The existing continuity rules
suspend affected paper setups and mark missed paths unknown. No retroactive
winning outcomes or precise entry opportunities are inferred from backfilled bars.

There is no automatic Windows boot task in this release. The launcher is the
explicit morning start. If startup fails, inspect `pilot-status.json`,
`pilot-launch.stderr.log`, `pilot-app.log` and `pilot-tunnel.log`; never turn on
default unauthenticated local mode behind the tunnel to work around a failure.

## Later 24/7 operation

The simplest first migration is one owner-controlled general Windows VPS running
MT5, the read-only-code collector and Observatory together. The client still uses
only the protected browser workspace. MT5 must remain running and connected on
the VPS; client MT5 does not need to be open merely to view our demo/reference
feed. Windows, data retention, backups and provider entitlements need sizing and
verification before choosing/purchasing a host. A broker's MT5-only hosting product
is not automatically a Windows VPS that can run Python and Cloudflare.

Moving the current demo collector to a new computer requires deliberate terminal
installation, demo account/server/symbol verification and re-enrolment. Its pins
are not portable proof of identity. Windows DPAPI provider secrets must be entered
again under the new operator account/machine; do not blindly copy local credentials.
Matching the client's future execution account is a separate feed enrolment task.

For that stage use a stable inexpensive owner-controlled domain, a persistent
Cloudflare Tunnel and full Access policy/MFA controls. Quick Tunnels are temporary
test infrastructure with no uptime guarantee. A later Linux app plus separate
Windows MT5 collector needs authenticated remote ingestion, which is not yet built.

## Verification and limits

The actual public HTTPS pilot now passed owner and client sign-in, chart loading,
live polling with fresh XM quotes/forming candles, owner management, client
permission denials and sign-out. No JavaScript/CSP errors were detected. Anonymous
market API/asset/admin requests receive 401; the anonymous workspace redirects
to the application login. See `VALIDATION_V16_1.md` for reproducible evidence.
No mailbox password or PIN is requested by the application.

This pilot is one private workspace shared by invited users. It is not a
multi-tenant service. Provider display/storage permissions and commercial terms
remain separate from successful API connectivity. No statistical model, broker
identity or trading capability is validated by secure login.

Cloudflare references checked 6 October 2026:

- [Quick Tunnel email gate and limitations](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
- [Official connector downloads](https://developers.cloudflare.com/tunnel/downloads/)
