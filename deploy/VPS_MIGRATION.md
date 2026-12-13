# Always-on deployment preparation

These files prepare the current Python service for a Linux host. No VPS has
been purchased, accessed, or deployed by this change. Provider/account selection,
SSH access and the actual cutover remain necessary.

Use one app process and one SQLite writer. The sample systemd unit binds the
existing server to loopback port 8765; publish through the existing named
Cloudflare tunnel. Do not expose 8765 directly or run multiple Uvicorn workers.
Training and foundation-model inference belong in a separate environment/process.

1. Provision a supported Linux/Python 3.12 host. Create an unprivileged `candlex`
   service user and `/opt/candlex`. Install the application with its existing
   `deploy/requirements-runtime.txt` into `/opt/candlex/.venv`; no research libraries are
   required for numeric shadow-model inference.
2. Copy source, static assets and the verified compressed shadow-study artifacts
   under `data/forecast-research`. Exclude `.tools`, Windows virtual environments,
   temporary tests and unnecessary credentials. The full journal and accounts
   require a consistent SQLite backup, not a copy of a live `.sqlite3` file with
   its WAL omitted. Existing `scripts/backup.py` provides a verified backup path.
3. Preserve the actual owner/client access database from `.secrets/pilot`.
   Place the environment values from `server.env.example` in a private
   `.secrets/server.env`, owned by the service user with mode 0600. Confirm
   environment variable names against `AccessSettings.from_environment`.
4. Install `candlex.service` under systemd, adjust paths if needed, and start it.
   First restore can take several minutes. Confirm local `/login` returns 200,
   unauthenticated `/api/quant` returns 401, capture advances, UTC is checked,
   and authenticated health reports no fatal condition.
5. Configure a named Cloudflare connector on the VPS using the official
   [published-application instructions](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/).
   Its service origin remains `http://127.0.0.1:8765`. Keep tunnel tokens out of
   source, shell history, screenshots and shared logs.
6. At the agreed cutover, stop the laptop connector/capture, take a final
   consistent backup, restore it on the VPS, and start the new connector. Avoid
   serving the same tunnel from two independent journals: replicas may send
   clients to different account/data states. Verify `https://app.candlex.world`
   with the existing client account and confirm one writer remains active.
7. Test process restart, host reboot, network interruption, capture gap labels,
   client reconnection and recovery from low disk. Configure verified backups,
   retention and host monitoring before treating it as unattended hosting.

Delta PAXG/BTC public-data capture is portable. The local XM demo MT5 terminal
is Windows-specific and is not migrated by these Linux templates; its feed will
be unavailable unless a separate supported collector arrangement is built.
These templates do not add broker execution or remove existing research gates.

Telegram setup is at `/notifications`. Transfer the private file selected by
`GOLD_TELEGRAM_CONFIG` separately from source backups (they deliberately exclude
tokens). Give it mode 0600 under the service user. Stop the laptop alert worker
before starting the VPS worker: only one process should consume bot pairing
updates and deliver the shared outbox. Keep the main journal/outbox consistent
with the access database and private bot configuration during cutover. Test the
owner connection and a client connection after migration; do not send real trade
signals as connectivity tests.

## Compact profile and checks

Use Python 3.12 on Linux ARM64 or x86-64. Add `candlex-compact.conf` as
`/etc/systemd/system/candlex.service.d/compact.conf`, then reload systemd. It
limits optional history concurrency to one, reserves memory before admitting
heavy history work, and sets a 1.5 GiB memory high watermark / 2 GiB hard limit.
These are containment limits, not measured peak-resource requirements. Size
the host with additional OS/connector headroom and check actual startup peaks.
Do not run training on the capture host.

```text
python deploy/check_host.py
python scripts/smoke_compact.py
python deploy/build_bundle.py artifacts/candlex-runtime-NEW.zip
```

The smoke check uses isolated empty sample storage and offline feeds. ARM64
CPython 3.12 wheels for the pinned runtime were successfully resolved on the
preparation laptop; no Linux/ARM binary has been executed there. Docker is
installed but its daemon is stopped. Actual Linux startup, populated archive
reload, restart, reboot, network-drop and restore tests remain pending a VPS.
The portable source bundle excludes data, account databases, model artifacts
and secrets. Restore those separately from the verified recovery package.

The current [Oracle Always Free documentation](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
lists 1,500 A1 OCPU-hours and 9,000 GB-hours monthly (2 OCPU / 12 GB equivalent),
plus 200 GB combined boot/block volumes. An older Arm page lists a different
allowance; use the actual tenancy console quota before allocating. Availability
and idle-instance reclamation apply. Do not promise perpetual availability or
that a 1 GB micro host can run every feature.

Follow `docs/BACKUP_AND_STORAGE_PLAN_20261029.md` for external backup preflight,
account recovery, isolated restore and storage-tier prerequisites. Preserve the
new per-user `data/workspace.sqlite3` alongside the journals. No production
cutover or full snapshot has happened; no VPS or external destination is available.
