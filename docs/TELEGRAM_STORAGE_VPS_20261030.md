# Candlex Telegram, storage and VPS preparation · 30 October 2026

The private setup page is `/notifications`, linked from Manage access and the
chart Alerts panel. Source backups exclude the bot token. No live orders are
enabled by this work.

## Connect accounts

1. Sign in as the owner. Paste the BotFather token in the password field and
   select **Verify and save bot**. It is validated against Telegram; an existing
   webhook is rejected without changing it. No token is returned to the browser.
2. Select **Connect Telegram**, open the generated link and press **Start**.
   Single-use pairing links expire after 15 minutes. They bind the current
   authenticated account, never a client-supplied username or chat ID.
3. Send a connection test and check its delivery status. Each client does the
   same from their own Candlex login. One private Telegram chat cannot be linked
   to two application accounts.
4. Configure signal markets, timeframes and categories per account. Owner copies
   identify the subscriber. Disabled accounts and disconnected recipients are
   checked again before sending. Bot changes clear pairings and cancel old sends.

Price watches and subscribed setup transitions retain their existing ownership.
Independent qualified-entry events require the engine's existing post-confirmation
quote/risk checks and explicit costs; candle-confirmation-only candidates are
excluded. Paper-active, stop, target, timed exit and interruption events are
separately labelled. A queued entry candidate expires after two minutes. Forecast
probabilities do not independently create a trade alert.

Personal thesis notifications are subscribed through the existing “Why this
entry?” evidence flow. Notifications freeze the assessed entry/stop/target when
available. Independent paper events use the existing declared cost profiles and
paper-enable controls; those controls were not changed by this work.

The durable outbox uses incremental journal cursors, bounded batches and stable
source/stage/subscriber identities. Restart does not repeat delivered messages.
Explicit temporary errors receive bounded retries; ambiguous send outcomes are
marked uncertain instead of being blindly resent. Pairing polling failures do
not prevent queued alerts from being attempted. Connection tests are limited to
one per account per 30 seconds.

## Storage changes and recovery proof

Future depth snapshots use gzip level 6, retaining the original decimal strings,
normalized event, timestamp and existing five-second sampling. The 48-book sample
benchmark was 1,240,255 bytes at level 3 versus 1,033,867 at level 6 (16.6% smaller
for that payload sample, not a whole-database reduction). No historical rewrite
or volume/footprint deletion was performed.

The 6 October immutable legacy backup was losslessly packed into a 554,072,527-byte
`journals.zip`. Original database files total 3,489,263,616 bytes. Original legacy
hashes are preserved in `LEGACY_SHA256.json`; the modern archive manifest and all
uncompressed member hashes were independently checked. An isolated restore of
all three databases passed checksums and SQLite quick_check. Its disposable files
were removed, while proof remains at
`artifacts/telegram-20261030/legacy-backup-RESTORED.json`.

Automatic approval review blocked removal of the uncompressed recovery originals,
requiring an isolated verified restore and explicit approval. The restore is
complete, and the user explicitly approved removal. The three exact duplicate
original database files were then removed, reclaiming 3.25 GiB (2.73 GiB net
compared with the pre-packing state). The
conversion tool defaults to preserving originals and requires a matching restore
proof for removal. This is an old recovery snapshot, not a current full backup.

The main journal remains about 20.5 GB. The current full-backup space requirement
still exceeds free D: capacity; an external/off-machine destination is needed.
C: had about 0.65 GiB free and a 16.18 GiB Windows pagefile. No OS memory settings
or personal files were changed. Do not disable paging as a storage workaround.

## VPS decision

Planning target for public Delta capture, charts and alert delivery: 2 CPU cores,
4 GB RAM minimum, 8 GB preferred, 100 GB initial SSD/NVMe plus independent backups.
Large model training is outside this runtime budget. Long-term unlimited history
still needs compressed archival storage and disk monitoring; no finite VPS disk
can be guaranteed never to fill.

Oracle's current official Always Free documentation lists A1 Flex with 1,500 OCPU
hours and 9,000 GB-hours per month, equivalent to 2 OCPUs/12 GB for an Always Free
tenancy, with 200 GB combined boot/block volume allowance. This is a suitable
capacity target to test. Home-region capacity and idle-instance reclamation are
material operational constraints; it is not a guaranteed always-on client SLA.

Official sources checked on 30 October 2026:

- https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
- https://www.milesweb.in/hosting/vps-hosting/price
- https://www.hostinger.com/in/vps-hosting
- https://core.telegram.org/bots/features#deep-linking
- https://core.telegram.org/bots/api

Both published paid plans (SM-L2 and KVM 2) specify 2 vCPU, 8 GB RAM and 100 GB
NVMe. Use the user's actual monthly checkout quotes, ₹1,414.82 and ₹1,532.82,
respectively, rather than long-term advertised promotional monthly equivalents.
At those quotes SM-L2 is ₹118/month cheaper with the same published capacity.
Actual host performance and provider terms have not been tested.

No VPS exists yet. Linux/ARM deployment files and dependencies have been prepared,
but actual-host installation, sustained load, reboot, backup and restore testing
remain necessary. The Windows MT5 terminal requires a separate supported bridge;
it does not run as part of the Linux public Delta service.

## Verification

- Backend verification: 54 access/Telegram/depth/packing tests; further 19 focused
  setup/recovery tests; final Telegram/setup suite 13 passed after signal formatting.
  These overlap and are not summed as unique tests.
- Packing tests verify byte identity, integrity failure preservation, sidecar
  refusal, restore-proof requirement and default preservation of originals.
- Isolated Chromium desktop and 390px mobile checks passed: token field clearing,
  pairing status updates, test delivery, preferences, owner-only setup visibility,
  no horizontal overflow and no page errors. All Telegram responses in these
  tests were fixtures, with no actual bot token or external messages.
- Signal-inbox browser unit check passed. A later live check found the existing
  private legacy bot configuration that the initial token check had missed.
  Telegram getMe verified `Observatory_alert_bot`; the existing webhook was
  checked, its verified username was added to the private setup metadata and
  existing owner pairing was preserved. No token needs to be entered again.
  Client pairing still requires its own signed-in account and Telegram Start
  action. The owner connection-test result is recorded separately under
  `artifacts/telegram-20261030/owner-connection-test.json`.
  The real owner test was delivered successfully. The client has not yet paired.

The live main journal currently has no independent-engine cost profiles. Personal
price/setup alerts can operate, but independent qualified-entry events remain
gated until the owner supplies an explicit cost scenario; simulated paper entries
also require paper capture enabled. No fee or slippage numbers were invented to
force signals through those checks.

The single planned application restart retained supervisor PID 5400 and the
named Cloudflare service. New app PID 45804 reached ready state, capture remained
healthy with queue depth zero, public `/login` returned 200, and unauthenticated
Telegram endpoints returned 401. D: free space after cleanup was about 24.21 GiB.
