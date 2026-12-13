# Validation — 0.21.0

The Python suite passed: 203 tests, with one existing multipart deprecation warning. Alert tests cover Delta top-of-book crossings, freshness/gap baselines, account privacy, creator spoof rejection, recipient routing, durable delivery deduplication, rate-limit retry and ambiguous-send handling.

Node checks passed for the clock (UTC/IST, date rollover, 12/24-hour formatting and remembered preference) and sampled-depth rendering. App, workbench and notification JavaScript syntax checks passed.

The restarted public pilot was tested in an isolated 1920×1440 Chrome browser. Owner login succeeded; unauthenticated protected resources remained inaccessible. Existing Delta alerts had fresh quote baselines. Telegram configuration was connected and its worker was polling without error. Enable sound plus Test browser alert produced a visible notice and successful audio playback status. The desktop-notification control was present; OS permission/delivery was not granted or claimed by the automated check. No market alerts were created for this test.

IST/12-hour display showed Oct 07, 2026 12:15:00 AM for Oct 06 18:45 UTC, with AM/PM chart-axis labels and IST header/footer. The public page had no JavaScript errors or horizontal overflow. Screenshot and sanitized report: artifacts/public-alerts-v21-1920.png and .json.

The owner's Telegram pairing was confirmed, and Telegram accepted the clearly labelled connection-test message. Client Telegram recipients are not configured. Acceptance is not proof of a user reading the message. Actual crossing delivery remains dependent on a fresh live quote, the configured private chat and the running laptop/server.

The first public browser attempt preceded startup readiness and timed out; a subsequent transient API check failed. The final authenticated check passed after the pilot was running. The temporary Cloudflare link changed on restart. Stored workspace data and MT5 were retained.
