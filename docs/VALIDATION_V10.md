# Version 0.10 validation — 2026-10-04

Pre-change recovery snapshot: `backups/observatory-20261004T135411Z`.
Source archive checksum and both SQLite integrity checks passed; credentials
are excluded. The final source/data snapshot is listed in the delivery message.

## Behaviour covered

- Separate developing-bar OHLC/range/wicks/open return/position/countdown and
  prior closed-bar ATR. Volume is a provider snapshot compared explicitly to
  prior full bars, not fabricated live delta or final relative volume. Forming
  OI remains unavailable. Confirmed features/journals are not mutated.
- Client thesis API with geometry, instrument and drawing-link validation;
  append-only edits, hard invalidation, expiry and archive. Autonomous paper
  research remains separate. BTC client-conditioned watches are experimental;
  autonomous BTC paper hypotheses remain disabled.
- Long and short contact/reclaim/later follow-through; no retrospective,
  revised, historical, future, gap-crossing or wrong-market entry evidence.
- Actual ask/bid entry geometry; chasing, spread, unknown costs, poor assumed
  net R:R, stale/future quotes and offline capture block qualification.
- Lost reclaim requires new confirmation. Entry windows expire without invented
  fills. Restart resets unfinished evidence and preserves terminal invalidation.
- Live zone proximity is a separately labeled quote observation; it cannot
  turn an unfinished candle into confirmed entry evidence.
- Thesis/rule/evidence/version records included in research export checksums.
- Optional MT5 probe tested with a fake terminal: exact account/server pinning,
  refusal of reported trading permission, redacted market-only output and
  shutdown on failures. No real MT5 account connected or package installed.

## Verification

The final full regression suite passed 92 tests; focused live/entry checks also
passed, including proximity-is-not-confirmation and derived-interval live display.
Node chart-math, chart-zone and
live-display suites pass; all edited JavaScript passes syntax checking.

Real service/API/SSE check: schema 3, `client-entry-v1`, no capture failure,
queue zero, developing candle excluded from completed bars. Final API requests
147/125/155/128 ms (an earlier cold request was 1,926 ms). SSE updates 503–586 ms apart;
last measured OHLC snapshot age 1.37 s. These are observations, not performance
guarantees. `artifacts/verification-v10.json` contains the measured payload.

Browser verification: real BTC Live/Closed inspector; desktop/narrow layouts
without horizontal overflow; a temporary clearly named QA thesis saved through
the UI, edited and archived; a test chart level selected, copied through **Use
for entry**, and archived afterward. No client screenshot levels were armed.
No browser errors observed. Screenshots are under `artifacts/`.

## Limits

No calibrated probabilities, profitability result, optimum entry/SL/TP,
broker execution feed, lot sizing, account headroom, automatic orders, hosted
authentication or secure remote bridge is claimed. Provider trade timestamps
currently lead receipt by about three seconds in observed Delta samples. The
display discloses this; non-future quote qualification blocks affected entries.
Correct machine/provider clock reconciliation is still required before relying
on live entry candidates. Do not “fix” it by silently rewriting timestamps.

Targets/invalidation are the trader's explicit hypotheses. Confirmation and
risk constants must be compared empirically with alternatives and realistic
costs, walk-forward tests and an untouched test period. Research exports verify
confirmed feature replay; entry-assistant statistical outcome/replay evaluation
is a subsequent research task, not an implemented edge validation.
