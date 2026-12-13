# PAXG paper stop audit · 3 November 2026

The reported 5m failed-break/reclaim long has a recorded paper entry followed
by a recorded stop. Source:
`8316bfc9a269f9eb2024bb5c3a01e4087a5423e2d173a4519d6036431cdbf356`.
The original source and its outcome were not modified.

- Entry: 3,954.40 at 00:45:05 IST.
- Stop: 3,951.97; target: 3,966.80.
- First eligible observed exit: 3,951.90 at 00:47:38 IST, below the stop by 0.07.
- Elapsed paper holding time: 152.99 seconds.
- Frozen price risk: 2.43; declared additional cost: 1.25.
- Scenario result: `(-2.50 - 1.25) / (2.43 + 1.25) = -1.019021739R`,
  rounded to −1.02R in Telegram.
- Target net R:R: `(12.40 - 1.25) / 3.68 = 3.029891304R`.

The exit is an observed opposite-side quote, not a guaranteed stop-price fill
or a broker fill. Taker-fee estimate coverage checks the declared budget; it
does not establish a profitable entry. The quoted 24.8% break-even threshold
comes from the planned payoff ratio, not a predicted or measured win rate.

Telegram API acknowledgment followed the paper-entry event by 3.28 seconds
and the stopped event by 1.21 seconds. Phone receipt/display time was not
measured. The entry and stop notifications agree with the journal.

The screenshot retains an open-paper card with a pre-entry checklist, including
pending fresh-quote checks. Its capture time relative to the stop is unknown,
so the screenshot alone cannot prove it remained open after the stop.
The checklist itself is inappropriate for a recorded paper position.

Release 88 replaces that checklist with a tracking summary, recorded prices,
entry time, latest status-check time and a link to Paper trades. Stale snapshots
show **Last known paper position · status unconfirmed**, with no open-position
badge. A fresh snapshot omitting a stopped source removes it from active cards.
Closed journal cards display exit time and price. No strategy rule or stop was
changed because of this individual loss.

Two interface suites passed, covering the new open/stale/removed state sequence,
absence of pre-entry checks on open positions and existing notification routing.
No backend restart was required. Evidence and hashes:
`artifacts/paper-stop-20261103/source-trace.json` and `release.json`.
