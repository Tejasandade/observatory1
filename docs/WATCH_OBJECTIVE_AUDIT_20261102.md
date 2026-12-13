# PAXG watch objectives, entry qualification and alert timing

The three reported watches reached their frozen price objectives. None recorded
a held-retest confirmation, assessed entry or paper admission. These are three
related watches around one PAXG move, not three independent executed winners.
The separate swing model's statistical gate did not block their entries.

## Exact cases

Times below are IST on 2 November 2026. Objective times are the first matching
saved checked-book samples found by the audit; books were archived every five
seconds, so these are not exact first touches in the market.

| Frame | Frozen retest boundary | Conditional objective | First sampled bid reaching objective | Confirmation / paper entry | Telegram API acknowledgment after watch creation |
| --- | ---: | ---: | --- | --- | ---: |
| 5m | 3,915.60 | 3,925.60 | 19:07:27 | Neither recorded | 3.329 seconds |
| 15m | 3,916.20 | 3,929.70 | 19:08:04 | Neither recorded | 2.325 seconds |
| 1m | 3,922.90 | 3,940.20 | 19:08:29 | Neither recorded; later expired | 1.045 seconds |

The 5m and 15m source candles closed at 19:00. The watch decisions appeared about
five seconds later, after the completed candle arrived. Thus candle-close to
Telegram acknowledgment was approximately 7.7–8.7 seconds. Phone delivery and
display time are not observable from the Telegram send API acknowledgment.

The rule required a later directional candle to retest the frozen boundary and
close outside it, then another completed candle to cross that retest's extreme.
The candles in this audit continued away from the boundary instead. A frozen
boundary on a preview is not an observed executable entry price.

## Live changes in release v85

- A persistent operational observation records a fresh opposite-side quote
  reaching a watch objective before any entry. The watch then displays
  **Objective observed · no entry** and becomes ineligible for new client-entry
  notifications/reservations. No fill, profit or winning trade is fabricated.
- Enabled watch subscribers can receive one **WATCH ENDED** notification after
  such an observation, provided their original watch was delivered. Recipient,
  opt-out, expiry and stage checks still apply. No manual test messages were sent.
- Waiting for a held retest is labelled as waiting. A real account/news blocking
  check remains visible as **Account blocked**. Pending cost/confirmation checks
  alone no longer produce that misleading headline.
- Conditional chart previews label the line **Retest boundary** or
  **Confirmation trigger**, and the objective **Watch objective**. Assessed
  quotes and recorded paper entries have their own labels.
- Telegram pairing polls run as one bounded background task. Signal delivery no
  longer awaits an unrelated pairing HTTP request, and the delivery poll interval
  is 0.5 seconds. Watch messages include candle-close, observation and dispatch
  timestamps plus age at dispatch. These are not phone-arrival timestamps.

The observation adapter delegates the original autonomous producer unchanged.
It does not rewrite frozen plans, historical lifecycle transitions or paper
research outcomes. The operational client gate has its own version/code identity.
Reference experiments can retain their original lifecycle, while the client
overlay refuses a new entry from an already-consumed watch objective.

The tested release required one planned application restart, preserving the
supervisor and named Cloudflare tunnel. No paper positions were open at the
pre-release check. The app returned to ready state, Delta capture resumed and
the permanent public login returned HTTP 200. The first live objective-before-
entry observation was subsequently saved by the new adapter. Recent new-watch
API acknowledgments in the bounded sample were approximately 1.0–2.6 seconds;
this small sample is not a latency guarantee.

The final bounded health check found the application ready with a 0.09-second
processing-heartbeat age and public login HTTP 200. Both assets had recently
archived checked books. Three live objective-before-entry observations were
persisted; no Telegram deliveries were queued, retrying, sending or uncertain.
The five delivered messages in the recent one-hour sample had source-to-API-
acknowledgment times of 1.12–3.63 seconds (median 1.88 seconds). Application
resident memory was about 245 MiB; total laptop memory pressure is separate.
No private recipient IDs or message contents are included in the health proof.

## Earlier-entry research

A separate frozen experiment tested admission after a completed range break,
without waiting for the later retest. It used 203,184 saved native Delta bars
across BTC/PAXG 5m, 15m and 1h. Objectives and structural stops were known before
entry. Fills were delayed a full additional native interval; stress added more
delay/cost and adverse stop fills. Dual-barrier bars were charged as stops.
Overlapping horizons could not open multiple simultaneous positions in one
asset. The displayed 2 November winners were outside the evaluation window.

The September–October evaluation admitted **522 related simulated trades** and
lost **137.31 planned-risk units** after modeled costs; both assets' totals were
negative. July–August qualification was also negative. Its historical gate
failed, so this earlier-entry rule was not connected to client signals.

These are experimental normalized-risk results, not account returns or broker
fills. The price periods were inspected in earlier project research, so the
chronological split is not certified untouched. Initial v1 artifacts are kept;
v1.1 corrects conservative price-grid rounding, and both results are negative.

## Verification and artifacts

- 45 relevant Python checks covered observation persistence, future/stale quotes,
  opposite-side price selection, account reservations, source immutability,
  subscriber isolation, deduplication, API parity and slow pairing requests.
- The interface tests verify watch/entry separation and appropriate headings;
  chart replay isolation checks cover the modified preview renderer.
- The earlier-entry replay reproduced six result paths / 3,434 related resolved
  admissions, with zero discrepancy in independent net-R arithmetic. Repeated
  scenarios are not independent trading evidence.
- Both pre-existing frozen producer protocols still match their code hashes.

Detailed evidence:

- `artifacts/watch-audit-20261102/reported-cases.json`
- `artifacts/watch-audit-20261102/release.json`
- `artifacts/watch-audit-20261102/restart.json`
- `artifacts/watch-audit-20261102/health-check.json`
- `artifacts/breakout-admission-20261102-v1_1/protocol.json`
- `artifacts/breakout-admission-20261102-v1_1/report.json`
- `artifacts/breakout-admission-20261102-v1_1/replay-proof.json`
- `backups/watch-lifecycle-20261102`: source originals and a consistent small
  workspace backup; the large live journal was not copied or removed.

## Confidence work

The original perpetual-cost swing test keeps its failed statistical result.
The separate [fully funded spot study](FUNDED_SPOT_SWING_20261102.md) passed its
defined 2021–2025 historical absolute-profit checks with the signal rule
unchanged. Its later frozen 2026 extension **failed**: the fresh-account
double-cost case lost 0.64%. It remains research only. It is a different
execution contract, before personal taxes, with no borrowing or perpetual
funding. Neither the older historical pass nor the current watch objectives
validate the Delta futures entry engine. No live qualification checks were
loosened to manufacture an admission.
