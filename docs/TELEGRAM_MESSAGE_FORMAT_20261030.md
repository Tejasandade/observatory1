# Readable Telegram trade messages · 30 October 2026

Telegram entry, paper outcome, delayed status and setup messages now use distinct
headings, blank-line groups, labelled prices, rounded scenario ratios and local
IST timestamps. HTML formatting escapes every user-provided value. A single
**Open chart** inline button carries the market/timeframe link, keeping the long
URL out of the message body. Missing values are omitted rather than shown as
`None`. Long internal engine explanations are not repeated on every paper fill.

Paper-only status, delayed delivery, unknown quote paths and cost-scenario
qualifiers remain explicit. Recovery messages preserve the original recorded
time and are never presented as fresh entries. Outcome messages include the
observed paper exit and signed scenario result in R, not account cash P&L.

Example layout, using the previously recorded PAXG paper trade (not a new signal):

```text
Candlex · TAKE PROFIT HIT
PAXGUSD (Delta) · 5m · SHORT

Paper entry: 3,962.30
Stop loss: 3,968.34
Take profit: 3,944.20
Net R:R (scenario): 2.31 : 1

Paper exit: 3,941.60
Result (scenario): +2.67 R

Time: 30 Oct 2026, 07:03:29 PM IST
Account: owner

Paper simulation · No live order placed.
```

Both subscribed Delta markets, PAXGUSD and BTCUSD, are captured and scanned across
1m, 5m, 15m, 1h, 4h and 1d independently of the currently selected browser chart.
The owner's saved preferences enable both markets and these six intervals.
Only qualifying entry/lifecycle events produce the corresponding trade messages;
the market chart selection does not change the notification subscription.

New application workers format their outgoing messages directly. The currently
running application is retained to avoid interrupting capture: its existing
queue collector also updates already-delivered bot messages with the new format.
This creates no duplicate notifications. Successful edits are durably marked by
message ID and format version; retries edit the same existing message. It checks
current account/recipient authorization and bot identity before editing. This
presentation layer retires with the collector on the next normal app restart,
when the native send-time format takes over. Initial push previews in this live
session can retain the prior layout until the message is updated/opened.

Verification: 24 Telegram, clock, routing, setup and presentation tests passed.
Coverage includes both market subscriptions without chart context, HTML escaping,
rounding, IST time, missing values, latest-state recovery, safe edit retries,
disconnected recipients and avoiding duplicate sends. Telegram accepted all three
recent message presentation updates. The market app remained PID 21620, capture
remained ready and the collector reported no errors.
