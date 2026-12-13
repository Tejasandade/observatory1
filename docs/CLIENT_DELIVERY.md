# Client delivery and owner-controlled access — 6 October 2026

The preferred product is a private hosted workspace. Keep the application,
numeric engine, databases, provider keys, deployments and access management on
a computer/server controlled by the owner. The client receives a URL and an
owner-granted account, not the project folder. Browser code is necessarily
visible to a browser user; backend source and research archives are not served.

## Cheapest practical pilot

Run Observatory and the selected XM demo terminal on the existing owner Windows
PC. Version 0.16.1 supports a temporary HTTPS Quick Tunnel with the application's
private account, session and role controls. No domain or Cloudflare
account is required for that temporary route. See `PILOT_DEMO.md` for the prepared
owner/client accounts, management page, one-click start/stop and restart behaviour.
Keep the PC awake, its Internet connection working and MT5 connected. Closing
MT5, sleeping/restarting the PC or losing connectivity interrupts observation;
there is no guaranteed 24/7 service from a laptop.

Cloudflare currently advertises its free Zero Trust plan for up to 50 users.
It does not supply the computer that runs our Python process, MT5 or database.
A persistent public hostname normally uses an owner-controlled domain; an
existing domain avoids a new domain purchase. Domain, electricity and backup
storage costs are separate. Quick Tunnel hostnames change, have no uptime
guarantee and do not support SSE. The pilot browser now uses authenticated finite
polling (~1s after each completed response), so that limitation no longer blocks
the temporary demo. Production should still use a persistent tunnel and Access.

The laptop pilot uses app authentication through a temporary HTTPS Cloudflare
tunnel. Anonymous workspace requests redirect to app login; market API/asset/admin
requests receive 401. Owner and client external sign-in, chart polling and role
restrictions have been verified. The experimental Quick Tunnel PIN gate was
removed after a measured few-second cookie lifetime blocked login before the
app checked credentials. No domain, paid hosting or provider service was bought.
Never expose default local mode through a tunnel. Full persistent Access/MFA
remains the later hosting step; the current pilot is password authenticated.

## Server phase

For an early 24/7 installation, one owner-controlled Windows VPS can run MT5,
collector and Observatory together. This avoids needing the separate remote
collector transport immediately. Its OS licence, memory, disk, backup and
administrative access must support the full application; an MT5-only virtual
hosting subscription is not automatically a general Windows VPS.

The later split is a Linux server for the application/research engine plus a
small read-only-code Windows collector beside the selected MT5 terminal. The
collector sends authenticated encrypted observations outward to the application.
It gets a dedicated revocable credential restricted to ingestion, not a browser
owner account. It exports selected market observations, not trading passwords,
balances, positions or order commands. Collector enrolment and remote ingestion
are not implemented in v0.16; the current collector remains local and pinned.

As a price illustration, Hetzner's European CX23 Linux cloud server is listed
at EUR 5.49/month excluding VAT and IPv4 after its 15 June 2026 adjustment.
This is an application-server base price, not the whole system cost or a
verified capacity guarantee. Backups, retained raw history, storage growth and
the Windows collector are additional. Choose capacity after measuring memory,
ingest/replay load and retention; the live database is already sizeable.
No provider is selected or purchased automatically.

Giving the client the complete backend on a PC they administer gives them the
ability to copy or alter it, including bypassing local licence checks. Packaging
or obfuscation does not provide reliable owner control. A thin collector can be
distributed later because the proprietary decision engine stays on the server.

## Private workspace boundary

Version 0.16 supports ONE private workspace per application instance. Its invited
users share that workspace's drawings, theses, market evidence and paper journal.
Owner and trader collaboration inside that workspace is intentional. This is
not a tenant isolation system: do not invite unrelated clients into one instance.
For the first clients, use separate instance/data/access directories. Later,
implement tenant identities throughout storage, computation, APIs and backups
before pooling clients into one process. Changing a workspace label is cosmetic;
it does not create or isolate a tenant.

Private mode protects the page, scripts, market/history APIs, OpenAPI, stream and
finite live snapshots. There is no public registration. Version 0.16 adds an
owner-only management page/API to grant, reset, revoke and disable users; the
server-side CLI remains recovery. Traders/viewers cannot read or invoke that API.

| Role | Permission |
|---|---|
| Owner | Read workspace, edit client context, configure cost/paper settings and manage accounts |
| Trader | Read workspace; create/update/archive drawings, levels and theses |
| Viewer | Read workspace only; may sign out |

Passwords use individually salted scrypt (N=131072, r=8, p=1); plaintext passwords
are not stored in the access database or logged. The first pilot handoff file
holds generated initial passphrases in a restricted owner-only directory; it is
not served or exported. Sessions use 256-bit random tokens with only
their SHA-256 hashes stored, an absolute 8-hour expiry, HttpOnly/SameSite=Strict
cookies and Secure/host-only cookies for HTTPS. A successful new login revokes
previous sessions for that user; multiple tabs sharing one browser cookie work.
This is a concurrent-session limit, not hardware/device identity or an assurance
against credential sharing. Password reset, disable and explicit session revocation
take effect on the next request; an already-open live stream checks every 0.5s
and terminates on revocation. Already delivered browser data cannot be recalled.

Sign-in attempts are limited across process restarts: 6 per normalized username
per 15 minutes and 30 across the workspace per 5 minutes. Valid credentials can
also be temporarily limited after repeated attempts. The production gateway must
additionally rate-limit abuse and require MFA. The pilot uses the app passphrase
without an emailed PIN layer. The application does not yet implement its own
MFA, SSO federation, credential reset email or device enrolment.

Unsafe requests require bounded JSON bodies and, in private mode, the exact
configured Origin. Forwarded headers and purported Cloudflare email headers do
not grant identity or permissions. Administrative writes are deny-by-default for
traders; adding a future API does not grant trader write rights automatically.
Audit entries record account changes, sign-ins, sign-outs and authenticated writes;
they exclude passwords/session tokens. This log is owner-local, not a tamper-proof
external security ledger. Private authentication does not validate trading edge.

## Server-side setup (reviewed commands, not automatically executed)

From the owner-controlled project directory, create the owner first. The command
prompts for a passphrase privately; do not pass passwords as command arguments.

```powershell
python -m gold_observatory access grant owner@example.com --role owner
python -m gold_observatory access grant client@example.com --role trader
python -m gold_observatory access list
```

Configure the running process (example hostname, replace with your own):

```powershell
$env:GOLD_ACCESS_MODE = 'private'
$env:GOLD_ACCESS_ORIGIN = 'https://desk.example.com'
$env:GOLD_WORKSPACE_LABEL = 'Client private workspace'
python -m gold_observatory serve
```

The launcher reads process environment; `.env.example` is documentation and is
not auto-loaded. The server still binds 127.0.0.1. The proxy must preserve the
configured public Host and Origin; do not depend on untrusted forwarded headers.
Remote HTTP origins, wildcard hosts and startup without an enabled owner fail
closed. HTTP private mode is allowed only for authenticated loopback access with
an exact origin such as `http://127.0.0.1:8766`. The pilot may additionally configure
one exact local owner origin, with a separate cookie. This is not remote HTTP access.

`Start-PrivateObservatory.ps1 -Origin https://desk.example.com` is an owner-side
launcher for those settings; it restores the calling shell's environment when
the application stops. It does not grant accounts, enrol terminals or create a
tunnel. A review template is in `deploy/cloudflared.example.yml`: persistent
hostname, explicit public Host, required connector validation of the Access JWT,
and a 404 catch-all. Replace its placeholders only after creating the protected
application and tunnel in the owner-controlled Cloudflare account. This template
has not been tested against a live Cloudflare deployment.

```powershell
python -m gold_observatory access revoke client@example.com
python -m gold_observatory access disable client@example.com
python -m gold_observatory access reset client@example.com --role trader
```

`revoke` signs out sessions but permits a later login. `disable` removes access
until an explicit `reset` re-enables the user. `reset` rotates credentials/role
and signs out existing sessions. The last enabled owner cannot be disabled or
demoted until another owner exists. Anyone with server filesystem/CLI control
can administer access; keep that access exclusively with the owner/operator.

Access storage defaults to `.secrets/access.sqlite3`, separate from market and
research exports. Secure its directory/ACLs and encryption-at-rest backups.
Source archives deliberately exclude `.secrets`; they do not back up user
credentials. Back up this database separately with a consistent SQLite backup,
or re-grant users after recovery. Do not copy our local Tiingo/MT5 configuration
or accounts to clients. Deployment accounts/domain/VPS must be owned by you;
client access never includes provider dashboards, tunnel tokens, server/RDP or
source backups. Disable remote access immediately if the owner control plane
or the selected feed's identity cannot be trusted.

## Delivery checks still required

Configure exact-email Cloudflare Access allow policies with MFA and short gateway
sessions. Keep all paths protected, including `/api/live` and `/static`. Configure
the persistent tunnel to validate the Access token at the connector/origin per
Cloudflare's guidance; avoid Access bypass policies and other publicly reachable
origin ports. Verify forbidden-user access, app/gateway revocation, expired sessions,
SSE reconnect/countdowns, role restrictions, independent private workspace data,
backup restoration and disconnect/restart behaviour through the actual hostname.

Provider data licences/entitlements must permit the intended client display and
storage before delivery. A successful API connection or demo account does not
prove redistribution permission. XM remains a broker CFD source; Delta and
Tiingo remain separate sources. Matching a future execution account still requires
explicit terminal/server/symbol verification; a demo quote is not a promised
execution price from the client's account.

Access controls materially reduce unauthorized use and protect the backend.
They cannot guarantee that an authorized user will never copy a screenshot,
share credentials/session material, or show the screen to someone else. Combine
revocation, MFA, one concurrent session and proportionate audit with an agreed
licence/use policy; do not claim impossible absolute prevention.

## Next engineering work

After access-controlled pilot preparation, continue verified MT5 terminal/feed
profile setup, broker session/DST handling, cost-scenario forward validation and
deterministic decision replay. Do not relax continuity gates or manufacture
probabilities to improve apparent signal availability. Remote collector transport,
multi-tenant pooling and calibrated forecasts require separate verified releases.

References checked 5–6 October 2026:

- [Cloudflare Zero Trust pricing](https://www.cloudflare.com/plans/zero-trust-services/)
- [Cloudflare application setup](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/)
- [Cloudflare access policies](https://developers.cloudflare.com/cloudflare-one/access-controls/policies/)
- [Quick Tunnel limitations](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
- [Connector-side Access token validation](https://developers.cloudflare.com/tunnel/reference/origin-parameters/)
- [Hetzner current price adjustment](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/)
- [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
