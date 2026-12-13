# Entry consistency audit · 1 November 2026

The previous reliability release covered independent entries. This audit found gaps in client-conditioned watches and queued delivery. These fixes improve causal and account correctness; no better forecasting accuracy or profitable edge is claimed.

## Corrected entry semantics

Client-entry rule v2 records `confirmed_us`, the time the completed follow-through actually became known. A market quote and its receipt must both follow that decision and be no older than five seconds. A quote received before confirmation cannot become a qualified entry just because it remains in the cache. The assistant selects the latest book/quote event rather than always choosing an older cached book.

The client-thesis adapter preserves the client's stop, target and chase rule. It does not silently alter prices. Shared checks verify current product metadata, the price grid for entry/stop/target, post-confirmation quote evidence, the frozen chase band, explicit costs and account restrictions. Unsupported execution sources remain chart context. Quote and account expiry boundaries are exposed to the UI.

Client watches remain watches. A qualified watch is not a reference-paper admission or a funded-account position, and it does not reserve account capital. The optional maximum holding-time selector supplies the declared horizon needed for overnight/weekend/news restrictions. If those restrictions apply and the horizon is missing, the account assessment is incomplete and blocks qualification. The setting does not close broker trades.

The chart's client cards, independent cards, detailed checklists, in-app watch notices and Telegram watch updates now present the same subscriber-specific assessment. Informational watch changes remain deliverable even when new entry conditions are blocked. Their recorded status is kept separate from current eligibility.

## Queued notifications

An account refresh clears pending risk reservations against the old declaration. Delivery now re-admits an independent signal atomically against the new declaration. This prevents multiple queued signals from all consuming the same newly available risk allowance. Repeated admission of the same source is idempotent.

Delivery checks both the frozen recorded quote and the current setup lifecycle. A cancelled/finished setup or an edited/archived client thesis cannot retain current entry eligibility. A newer quote is not substituted into an old message. Watch messages retain their informational role and never consume risk reservations.

Assessments expire at the earliest applicable quote, account-state, daily reset/session, holding restriction, news-review or news-coverage boundary. Slow responses and in-flight refreshes cannot extend cached eligibility. Both paper-entry and client-watch eligibility flags clear on expiry.

## Provenance and research scope

Operational decision records include the running gate's code identity, source/evidence identities and account revision. The independent reference-paper research protocol freezes the code that generates those paper paths. Operational notification/account overlays are audited separately because they do not generate global paper entries or fills. Neither layer enables live broker execution.

The original protocol is preserved exactly when a corrected candidate is explicitly registered. Its checksum, amendment reason and successor are retained. Previously observed results never move into the successor's untouched window, and a plain registration remains create-only. This amendment is driven by correctness defects, not by selecting an improved score. Current inspected historical studies remain exploratory.

## Validation performed

Tests exercise post-confirmation knowledge time, stale/future quotes, mixed book/quote selection, changed product/price-grid rules, account/news expiry boundaries, independent risk re-reservation after account refresh, cancellation/re-arming before delivery, subscriber isolation and watch-only Telegram routing. Synthetic browser checks exercise Normal-mode watch qualification, a switch to a blocked prop account without a page reload, persistence of detailed controls, holding-time edit values and 390px layout. No real Telegram test message or live order is sent.

The journal has approximately 20.83 GiB of active SQLite pages and the drive about 22.04 GiB free at this audit. A new full snapshot plus compressed copy and restore test cannot safely fit with reserve space on this drive. A full independent recovery destination is still required; no journal data was deleted.
