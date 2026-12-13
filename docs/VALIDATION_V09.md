# Validation — 0.9 live preview and trader context

Date: 2026-10-04. This validates engineering behavior, not predictive accuracy.

## Automated checks

- Full Python suite: **79 passed**. Existing security, market isolation, chronology,
  replay/export, methodology, chart history, revisions and paper checks included.
- The final UTC start guard was subsequently covered by **6 passing live-chart
  tests**. Partial observations never create feature/event revisions; completed
  REST bars still require the five-second grace period. Derived previews require
  a contiguous native prefix. Cross-market isolation, snapshot reconciliation,
  no summed trade volume and inactive-view expiry are checked.
- Node chart-live, chart-math and chart-zones checks passed. Chart-live covers
  forming/closed separation, zero/missing volume, countdown expiry, and resetting
  at rollover when the previous preview lacks provider close confirmation.
- Updated JavaScript parsed successfully with Node's syntax checks.
- One existing python_multipart import deprecation warning; no test failure.
- Windows default pytest temp-directory ACLs prevented fixture setup. The suite
  passed using a fresh project-local `--basetemp` directory outside the sandbox.

## Public live checks

`artifacts/live-check-v09.json` records a bounded read-only check across **two BTC
one-minute intervals** using the local SSE stream. **Three recent completed
BTCUSD candles matched the current Delta India public history API exactly** for
open/high/low/close/volume. The returned forming bar was separate from the closed
history and latest feature. BTC paper generation remained disabled. Queue depth
was zero; capture reported running with no fatal error.

The initial full-state read took 1,859ms. Subsequent steady reads in
`artifacts/performance-v09.json` took **110, 110, 93 and 141ms**; queue depth stayed
zero. Latest confirmed-bar availability was **5.17 seconds after interval end**,
consistent with the deliberate five-second research grace period. Forming REST
snapshot age was 2.16s in that observation. These are spot measurements, not a
latency/completeness SLA or a claim that TradingView's entire history matches.

Provider trade timestamps led local receipt by about **3.1 seconds**. The UI
surfaces this discrepancy and bases countdowns on server UTC. Neither source
timestamps nor Windows time were modified. Price updates and last-trade/BBO labels
remain separate; no bid/midpoint is substituted for traded-price OHLC.

## Browser checks

- BTC OHLC legend showed `Vol 2,294 contracts · CLOSED` with Activity bars off.
- A live close countdown, separate last trade and bid/ask labels, forming preview
  status and clock discrepancy notice were present.
- The four “What to watch now” cards displayed current selected-market context.
- No horizontal document overflow was observed at the user's browser width.
- Historical inspector selection stays on confirmed candles; clicking a forming
  preview cannot request historical features for an unfinished candle.

## Practical limits

Network/provider processing adds latency. Forming REST snapshots are reconciled
approximately every two seconds only while views are subscribed; trade previews
depend on actual public message delivery. Volume is a provider snapshot, not a
complete reconstructed tape. A finished preview is never finalized by timer.
Chart patterns, EMAs, MTL and paper rules use confirmed bars.

Context cards contain transparent heuristic interpretations, not probabilities.
No tests here establish a trading edge, execution profitability, MT5 price parity,
whole-market liquidity, a verified OB detector or prevention of traps/reversals.
Actual execution-account feed and contract/risk profiles remain future work.

Pre-change source/SQLite backup: `backups/observatory-20261004T105756Z`.
Final source/SQLite backup is recorded in the completion message and backup manifest.
