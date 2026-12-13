# Chart notifications · release 87

The overlapping alert stack is replaced by **Activity** in the chart header.
Watch updates are quiet by default. They increase an unread badge and are
grouped by setup, with the latest phase and expandable details. An optional
Watch pop-ups switch permits one brief notice for a new watch; later phases
update its inbox row. Entry/recorded-paper and price alerts remain distinct.

Only one compact notice can be visible. It expires after nine seconds, or four
seconds for an opted-in watch. A watch cannot replace an important visible
notice. The close button works immediately; Escape dismisses the notice. Long
conditions stay in the inbox and cannot expand a toast across the chart.

Open watch / Review entry switches to the source asset and timeframe, then
opens the current Signals assessment. Ended or expired notices cannot authorize
an entry. Client-thesis alerts open client-level tools; price alerts open chart
alerts. Actions refuse to replace an active replay. Inbox closes outside or on
Escape and provides Mark read, Clear and delivery settings. Sound can be
enabled and muted from Alerts.

The page-local inbox keeps at most 60 grouped rows and 500 deduplication keys.
It does not create a second database or journal, and it resets on reload.
Telegram settings, subscribers, delivery behavior and recorded paper trades are
unchanged. No desktop permission was granted automatically.

Three Node interface suites passed, including routing to the correct asset,
timeframe and source tools, replay protection, stale notices, deduplication,
phase grouping, automatic expiry, single-toast limit and outside/Escape close.
The native Chrome view showed the new Activity control/inbox on the public
Candlex page. Source originals are in `backups/notification-inbox-20261102`.

No backend restart was needed. The final check found the app ready, a
0.73-second processing heartbeat, public login HTTP 200, the same application
PID and about 264 MiB resident memory. Archived books are sampled, so their
record ages are not the current UI quote ages. Frozen original candidate and
reference code checks still pass.

Release hashes and health proof:
`artifacts/notification-inbox-20261103/release.json`.
