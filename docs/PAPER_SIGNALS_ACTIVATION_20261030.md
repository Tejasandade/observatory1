# Paper signal activation · 30 October 2026

The user selected Oracle Always Free for a future hosting trial. No VPS has yet
been provisioned. This activation applies to the current laptop-hosted service.

Delta PAXGUSD and BTCUSD now have independent paper capture enabled across the
engine's six supported intervals: 1m, 5m, 15m, 1h, 4h and 1d. The existing minimum
scenario net reward-to-risk remains 1.5. Fresh quote, product, spread, structural
confirmation, entry-window and risk checks remain unchanged. No live order
execution, account connection, leverage or real position size was enabled.

Public product metadata was verified from the same Delta India endpoints as the
live feed. Taker commission was 0.0001 per side for PAXGUSD and 0.0005 for BTCUSD.
The declared fixed paper allowances are 1.25 PAXG quote-price units and 120 BTC
quote-price units. These are not cash costs per contract. They were rounded up
from two taker fees at the reference mark, 18% GST on fees, one assumed tick of
slippage per fill, and a 25% buffer. Spread remains included in bid/ask fills and
is not added twice. Funding is excluded. These fixed test scenarios require
review when prices, fees or expected holding costs change materially; they are
not verified account fees or full net trading returns.

The append-only cost-profile records, public-input snapshots, previous profiles
and verification result are recorded in
`artifacts/paper-signals-activation-20261030.json`. Previously no Delta cost
profiles were configured. Enabling does not manufacture a setup or replay an old
signal. The owner subscription baseline starts at activation time.

Owner Telegram entry and paper-lifecycle categories are explicitly enabled for
both markets and all six intervals. The paired owner received a clearly labelled
settings confirmation through `Observatory_alert_bot`. No test was presented as
a trade-entry signal. The client still needs to pair its private Telegram chat
through `/notifications` while signed in as the client. Owner copies continue to
identify the subscriber.

Existing entry-engine and Telegram suites passed: 25 tests. The one supervised
reload preserved Cloudflare and the supervisor. New app PID 21620 reached ready
state, capture was healthy, the queue was empty and public login returned 200.
No forecast reliability threshold or entry acceptance criterion was weakened.

To stop new simulated entries, disable paper capture for each market through the
existing owner cost-profile controls. Existing simulated positions continue their
recorded exit/unknown-path tracking; do not delete history. Telegram delivery
categories can separately be disabled in the account's notification preferences.
