# Joint forecast upgrade — 25 October 2026

For the subsequent shared BTC/PAXG interval-engine update, see [Multiscale forecast rollout](MULTISCALE_FORECAST_ROLLOUT.md). The fitted minute-checkpoint model described below still has its original BTC 5m scope.

## Released scope

BTCUSD 5m now has a minute-conditioned, versioned next-candle and trajectory model. Other intervals retain their existing models. The PAXG candidate was trained but withheld after the matched development check regressed against its incumbent. No live order path or paper-engine permission changed.

The model learns from four hours of completed one-minute candles using 41 multi-scale price, range, volume and prefix features. The head is a regularized linear classifier or shallow tree ensemble, selected and temperature/shrinkage calibrated chronologically. Production inference reads bounded numeric JSON and uses the standard library. Training does not run in the application or its request handlers.

The path library contains real complete six-bar OHLC sequences. Matching uses the actual observed historical minute prefix, instead of interpolating a hypothetical intrabar bridge. The next-candle probabilities reweight that same library. The chart's colour distribution, median and scenario shares therefore share a sample population. Whole-path representatives are examples, not precise predicted routes. Missing class support and small effective samples cause backoff, not invented examples.

Targets use the first positive-volume minute as the traded opening, reject gaps/unknown volumes, and distinguish exact red/green/flat from the previous one-tick neutral band. Native checks matched 3,900 BTC and 5,999 PAXG reconstructed candles. Saved prior studies and their manifests were not rewritten.

Each completed-minute checkpoint is immutable and expires from the current UI after 90 seconds or the current bar's end. Outcome scoring waits for the actual target closes, independently of that UI expiry. Restart reconstructions remain excluded from prospective scores. Next-candle hit rates and probability loss use candle colour; they do not borrow the multi-bar price-movement score.

## What the checks actually show

The bounded training history ends **21 October 2026 at 08:00 UTC**. The reserved 22 October–5 November outcome window was not opened by the research scripts. History consists of final revisions and has already been examined in earlier work; these results are development checks, not fresh out-of-sample proof or historical receipt-time replay.

On 120 fixed, equally spaced minute-4 cases from the later development period:

| Market | New colour accuracy | Incumbent accuracy | New Brier | Incumbent Brier | Decision |
|---|---:|---:|---:|---:|---|
| BTCUSD | 51.67% | 51.67% | 0.5080 | 0.5236 | Release as experimental; reduced probability error, unchanged hit rate |
| PAXGUSD | 39.17% | 43.33% | 0.6006 | 0.5836 | Withhold replacement |

Lower Brier is better. BTC's same-case frequency baseline was 55% accurate with Brier 0.5069, so this does **not** establish a reliable directional advantage. These percentages cannot be compared directly with the old 45.76% figure: the dates, sample, target construction and selected checkpoint differ.

A separate chronological partition calibrates a residual envelope across the next five candle closes. On 200 fixed BTC development checkpoints the envelope contained all five closes 85% of the time; individual-close coverage was 93.7%. Central path MAE was 102.48 versus 101.09 for the current-price baseline. Wider interval coverage is not better central-path accuracy, and this is not a guarantee about intraminute highs/lows. PAXG's corresponding joint coverage was only 69%; it was not released.

Artifacts: `data/forecast-joint-v1/protocol.json`, `candidate.json`, the two market reports, and `matched-incumbent-check.json`. `current.json` activates **BTC only**. The earlier `data/forecast-joint` build is a superseded development artifact with an incorrect PAXG tick assumption; it was never activated. The released build uses BTC 0.5 and PAXG 0.01 metadata contracts and rejects a changed live tick.

## Chart and operation changes

- Closing-price projections and hover targets use interval **end** times. Scenario candle outlines keep their opening-time positions.
- A minute-conditioned path starts at its actual completed-minute cutoff and mark, rather than placing that mark at the parent candle's opening time.
- The quant panel identifies the source, completed-minute checkpoint and shared distribution. Final-path direction shares are separate targets from next-candle colour.
- Replay, pinned-history, stale-input, offline and wrong-market guards remain active. The previous predictor is the fallback when the new bundle or fresh minute context is unavailable.
- Live forward scores remain separate by model, market, timeframe, target and minute checkpoint. Reliability labels and execution restrictions are retained.

The active compressed BTC bundle is about 1.22 MB. Ten local inference runs averaged about 13.4 ms each; this is a local measurement, not a latency guarantee. Bundles are hash-checked, dimension-checked, bounded in compressed and expanded size, and contain no pickled code.

Validation: 34 Python forecast/runtime/API regression tests and 22 JavaScript forecast/UI tests passed, including causality, first-trade openings, literal-colour scoring, immutable checkpoints, model-hash rejection, path maturity, stale fallback, UI source selection and projection time alignment.

## 26 October continuation: forecast ledger responsiveness

The laptop rebooted again on 26 October. Before that reboot, the saved journal contains issued BTC joint forecasts through minute 4, confirming that the first deployment was executing. The restart exposed recurring foreground delays in the existing `pending` and `target_summary` ledger queries. Their limits were applied after joins/scans over accumulated history.

Pending lookup now starts from 256 indexed recent issue IDs plus a rotating page of 32 older IDs. Old unresolved issues are revisited instead of silently discarded. Dashboard scoring is explicitly bounded to at most 400 targets from the latest 400 issues; the full immutable history remains stored. Tests with 12,000 resolved issues verify bounded SQL work and eventual retrieval of old pending issues. Local read-only measurements on the real database were 96 ms for pending lookup and 77 ms for the summary. This addresses these specific forecast-query stalls, not every possible cause of a laptop-hosted disconnection.

**Higher next-candle hit rate and a reliable central price route have not been established.** This release improves the BTC probability estimate, connects colour and path outputs, fixes target/plot semantics and adds evidence-preserving scoring; it does not relabel those engineering improvements as proven accuracy.

Deployment verification on 26 October at approximately 21:10 IST: the pilot reported running with live capture enabled and zero restart retries. Both the local and public `/login` endpoints returned HTTP 200. The forecast journal contained fresh BTC joint-model minute-2 and minute-3 issues at 15:38 and 15:39 UTC, each with six projected points. The previous application warning log had no entries after the pre-reboot session. This is a startup and forecast-liveness check, not a long-duration uptime claim.
