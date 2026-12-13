# Missing entry notifications · 30 October 2026

Two real Delta PAXGUSD paper entries (1m and 5m) passed the entry engine and
appeared on the chart, but their Telegram notifications were missing. Their
journal states, owner preferences and recipients were valid; the main collector
cursor had already advanced past both rows without creating outbox messages.

The market engine timestamps decisions with its checked application UTC clock.
The Telegram worker instead used the host clock. Recent stored SNTP calibrations
showed an offset of about +2.111 seconds. The worker's two-second poll therefore
saw newly written decisions as future-dated, rejected them and committed its
cursor past them permanently.

The permanent source fix makes Telegram use the same checked UTC clock as the
market engine. Truly future-dated autonomous journal rows are deferred without
advancing their cursor, so a later valid poll can process them. Source/stage/user
identities continue to deduplicate messages. No entry, cost or risk rule changed.

An application restart would suspend open paper paths because their quote
continuity could no longer be established. To preserve the currently running
positions, `scripts/telegram_clock_bridge.py` runs a temporary queue-only collector
for app PID 21620. It uses recent app calibration, an independent durable cursor,
an exclusive process lock and the same private recipient rules. It does not send
messages, poll Telegram updates or alter trading state. The existing app remains
the sole sender. The collector retires automatically when its source app PID
changes; the next app process loads the corrected implementation directly.

Only the latest recorded paper state per source is recovered, subject to each
account's subscription baseline. Recovery messages explicitly say **DELAYED
DELIVERY — NOT A NEW ENTRY** and retain the original event time. Their identifiers
match the original source/stage/subscriber identity, preventing repeat recovery
from duplicating delivery. Old unfilled entry candidates are not resurrected.

Both recovered owner messages were accepted by Telegram through the existing
application sender. Live evidence is in `artifacts/telegram-clock-bridge.json`
and the durable `telegram_outbox` / `alert_deliveries` tables. No application or
Cloudflare restart was performed during this repair. Client chat pairing remains
independent and required before private client delivery.

Regression coverage includes application-versus-host UTC, future-row cursor
deferral, sole-sender collection, preserving in-flight deliveries, latest-state
recovery, owner/client isolation, deduplication and expired-calibration handling.
