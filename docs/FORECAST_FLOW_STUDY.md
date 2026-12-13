# Sampled-flow research and directional evidence — 21 October 2026

This stage adds actual depth/trade inputs, an independently fitted challenger,
and prospective validation. **It has not established reliable next-candle
direction.** The existing PAXG 5m price model remains the client model while the
challenger is measured separately. Live order execution is not connected.

## What the archive supports

The Delta collector verifies order-book sequence and CRC32 before use. Its
archive saves a checked state about every five seconds. Those states support
sampled depth pressure, spread and microprice measurements. They do not recover
every intervening submission/cancellation or full-event order-flow imbalance.
Delta public trade receipts lack exchange trade IDs/sequence numbers in this
feed; matching quantities to venue totals does not prove a complete trade tape.

The reader rechecks the saved top-ten checksum, symbol, timestamps, sequence
metadata and normalized values. It excludes observations received after the
feature cutoff, even when their event timestamps fall inside the interval.
Unsequenced identical fingerprints remain an ambiguity flag; real trades are
not silently removed. REST trade samples are excluded.

The initial audit covered 7 October through 21 October 08:00 UTC:

- 1,254 candidate periods had at least some recorded depth.
- 128 lacked the required contiguous price context/target.
- 1,126 periods received full input-quality checks; 510 passed.
- Overlapping rejection reasons: 521 stale/sparse depth, 295 ambiguous trade
  receipts/delays, 146 unreconciled volume, 77 known interruptions.

These are not 510 days or 510 continuously observed sessions. They are single
four-minute prefixes of 5m candles. There was only a two-day final test with 102
eligible targets. Related candle outcomes had already been inspected in earlier
experiments. No untouched or prospective market-performance claim is made.

## Frozen challenger and result

The challenger has 89 inputs: the existing 65 price/volume inputs plus 24
sampled-book and trade-receipt inputs. These include time-weighted top-1/5/10
depth imbalance, microprice, spread, captured signed pressure, reconciliation,
latency, duplication ambiguity and coverage. They are features to test, not
assumed predictive truth.

The target is the **next unopened 5m candle's close versus its own open**, with
the verified 0.01 tick neutral band. Inference occurs after the fourth completed
minute of the current candle, before the target opens. This must not be confused
with the easier task of guessing the forming candle near its close.

Both flow and price-only controls use the identical eligible dates and purged
chronological partitions. Two earlier forward folds select logistic versus
shallow boosted trees separately for flow and price controls. Training used 329
origins, separate calibration 75, final test 102. The existing frozen v2 model
is an additional control. No candidate was chosen on the final test.

| Model | Next-colour accuracy | Brier error, lower is better |
| --- | --- | --- |
| Existing frozen v2 | 41.2% | .526 |
| Equally recent price-only control | 46.1% | .550 |
| Flow challenger | 52.9% | .549 |

The 53% headline is insufficient: only **4 of 14** calls above its predeclared
60% threshold were correct (28.6%). Probability error was worse than frozen v2,
and calibration was poor. The flow-versus-recent-control Brier interval crosses
zero. The two-day raw-accuracy comparison cannot establish reliability. This
candidate was therefore **not promoted to client directional calls**. Its fixed
weights can be scored in shadow, and the collected inputs can support a later,
separately registered training experiment.

Historical study: `data/forecast-research/flow-88fa561878d15c2f8652/`. Its model,
report, plan, compact dataset and per-origin input audit remain unchanged. The
initial plan binds the incumbent model (including its 0.01 tick); the registry
now also includes an explicit tick field for future experiments. No retrospective
result was rewritten by that registration hardening.

## Registered prospective test

The active plan is
`3855a63abf8adebb00387a8194737df2186d83f6280f07d3189f143d610cd2a6`.

**Window:** 21 October 2026 10:15 UTC through 20 November 2026 10:15 UTC
(15:45 IST on both dates). Final target receipts get a ten-minute settling
period before the result is frozen. Ending the window does not imply passing it.
The model cannot qualify early after a winning streak, and an underfilled or
failed window is not extended until it looks good.

The plan binds the numeric model hash, exact feature order, target/phase, and
six feature/inference/proof source files. Changes to those files require a new
registered experiment; incompatible versions cannot silently pool evidence.

The initial 10:05 protocol was superseded during deployment, before its first
registered target closed, to add a day-block lower bound for the selected hit
rate as well as the paired comparisons. Its plan, manifest and any initial
records were preserved with a supersession record. No model weights were changed
and no completed result was discarded or reused for the new window.

All gates must pass:

1. At least 1,000 resolved forward targets and 20 days with at least 20 targets
   each. Only forecasts actually issued before the target opens count.
2. At least 100 selected calls across eight days with at least three selected
   calls per day, and at least 5% selected-call coverage. The flow-only threshold
   is fixed at 60%; it is not a relaxation of the unproven v2 model's gates.
3. Input/prediction coverage of at least 25% of all possible target periods in
   the window, including time the laptop was off. At most 5% unknown outcomes.
4. Both a family-adjusted Wilson bound and UTC-day-block selected hit-rate lower
   bound above 55%, and selected
   probability calibration error no more than .08.
5. Positive family-adjusted UTC-day-block intervals for Brier gains over the
   recent price control, frozen v2 and fixed training-frequency baseline; also
   selected accuracy gains over both price controls. Blocks keep intraday
   dependence together. These are statistical tests under modelling assumptions,
   not guaranteed future hit rates.

Passed support applies only to this market, target and checkpoint, expires after
seven days, and can be withheld earlier if the latest 200 forward outcomes
deteriorate relative to the controls. The automatic outlook checks the certificate,
model/plan identity, target times, freshness, intervals and minimum evidence.
An uncertified challenger with a 99% prediction cannot replace the price model.
Disagreement and existing stale/replay protections remain active. No certificate
authorizes live orders or claims profitability.

## Runtime, persistence and operating requirements

The app reads at most 128 saved books and 10,000 trade receipts for a four-minute
prefix using a separate read-only WAL connection with a time budget. Work runs
off the capture event loop. It writes compact feature/provenance snapshots,
frozen candidate/control predictions and numeric outcomes; it does not duplicate
the full book archive. A reader failure records a quality rejection. A challenger
failure cannot clear the existing minute forecast or stop capture.

Each issue is immutable. Outcomes resolve from all five closed target minutes;
gaps stay unknown and restart reconstructions do not become forward evidence.
The fixed-window score uses indexed numeric aggregates, not repeated decompression
of the whole market journal. The final result is persisted once. Raw confidence
or a short run of correct candles cannot alter the rules or model weights.

The service must keep capturing for this to collect useful evidence. Laptop
shutdown/sleep, reconnection gaps and storage pauses reduce coverage and can
cause this window to fail. An always-on host is important for this requirement;
none was provisioned as part of this change. More historical total-volume
downloads cannot supply the missing depth/trade paths.

The UI shows progress inside **Quant → Why this outlook? → Direction validation**
without another confirmation mode. It shows the four sample-count minimums,
qualifying UTC days (not elapsed calendar days), latest input checks and the
earliest final assessment. For this registered window that is **20 November 2026
10:25 UTC / 15:55 IST**, after ten minutes for receipts to settle. The worker runs
about once a minute while online; if the service is offline, the result waits
until it resumes. This is an assessment time, not a promised qualification date.
Reaching the displayed count minimums cannot pass the statistical gates. The
display distinguishes collection, settling, a pending assessment, an unsupported
result and expired/withheld support. A stale previously clean input sample does
not appear healthy. These are presentation changes only: the source-bound model,
registered plan, proof rules and existing records remain intact.

## Files and operations

- Active configuration: `data/forecast-research/flow-current.json`.
- Registered plan: `data/forecast-research/flow-88fa561878d15c2f8652/forward-3855a63abf8adebb.json`.
- Feature reader: `gold_observatory/microstructure.py`.
- Offline experiment: `gold_observatory/flow_study.py`.
- Live recorder: `gold_observatory/flow_forecast.py`.
- Evidence gate: `gold_observatory/directional_evidence.py`.
- Tables: `flow_research_issues`, `flow_research_scores`, `flow_research_proofs`.

The registered experiment cannot be overwritten. A later challenger needs a new
registered configuration and an explicit new future window; it must not retune
itself against this test while continuing to call that test untouched.

To disable this collector for rollback, stop the backend, preserve/move the
active `flow-current.json` out of its active path, and restart. Keep all model,
plan and score records. The separate `minute-current.json` remains v2. Removing
the manifest without restarting does not unload an already loaded collector.

Validation: 56 affected backend tests and 11 JavaScript/interface checks passed.
They cover causal cutoffs, checksum/corruption, missing depth, volume and duplicate
checks, purged partitions, numeric inference, immutable records, reader failures,
restart exclusions, proof freezing/expiry and rejection of unqualified confidence.
Browser QA used separate synthetic data; its screenshot is not live accuracy evidence.

Primary references: [Delta public market-data documentation](https://docs.delta.exchange/)
for buyer-role and checked-book semantics; [Cont, Kukanov and Stoikov](https://arxiv.org/abs/1011.6402)
for research on order-flow imbalance. Their findings are motivation for a test,
not evidence that this PAXG model has a forecasting edge.
