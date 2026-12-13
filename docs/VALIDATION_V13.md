# 0.13 validation — 2026-10-05

Observatory is running on loopback with the pinned XM demo collector. No orders,
client-account connection, subscription, remote bridge or public deployment was added.

## Checks completed

- Full Python regression suite: **126 passed**. The subsequently added slow
  terminal-download timestamp regression also passed; the final broker/history/
  entry test module passed all **10 tests**. One existing multipart deprecation warning.
- All three Node chart suites and both modified JavaScript syntax checks passed.
- Native calendar tests cover raw XM Sunday W1, leap-February MN1, source-unit
  isolation, archive export/replay, native methodology access, bounded RPC,
  historical newest-completed admission and exclusion of stale historical quotes.
- Entry tests verify current ask/bid selection, unchanged client stop/target,
  pre-arming forming intervals cannot establish reclaim, blocked previews and
  unchanged confirmed model state. Background gaps do not become readiness.
- Feed-health tests distinguish fresh forming intervals with older closed history
  from stale snapshots. Slow-download tests assert availability after all reads.
- Isolated headless Chrome passed XM Live/Closed/Live inspector, live evidence,
  entry readiness with no thesis, seven higher intervals, broker history paging,
  BTC context isolation and **zero JavaScript exceptions**. Initial check harness
  errors/startup timing were fixed; final results are in
  `artifacts/xm-dashboard-v13-qa.json`.

## Observed live sample (not a coverage or latency guarantee)

| XM chart | Closed bars displayed |
|---|---:|
| 1h | 600 |
| 4h | 600 |
| 1d | 599 |
| 1w | 299 |
| 1M | 299 |
| 3M | 99 |
| 12M | 24 |

The one-minute Older candles action expanded 600 to **900** displayed bars and
reported broker history loaded. The browser maximum stays 3,000; live projections
stay 600 per frame. Incomplete quarterly/annual groups were correctly omitted.

The sample had a checked application UTC estimate, fresh XM and PAXG quotes,
and a stale Tiingo quote excluded from live confirmation. Confirmed horizon
timestamps and gap counts were visible. Daily history was old across the broker
weekend while Monday's forming interval and quotes were live; no weekend bars
were fabricated and strict confirmation stayed gated.

Screenshots `artifacts/continuous-analyst-v13.png` and
`artifacts/entry-readiness-v13.png` were visually inspected. The separate client
entry rule remains unvalidated; no probability, optimal entry/stop/target or
verified broker depth is claimed. See `LIVE_ENTRY_AND_HISTORY.md` for all limits.
