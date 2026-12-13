# Candlex quant and forecast module

The [regime and multi-horizon experiment](REGIME_FORECAST_EXPERIMENT.md) adds
specialist-model comparisons, separate 15/30-minute movement targets,
conservative cost scenarios and a frozen later-candle checker. None of its
candidates established reliable directional improvement. Quant → Why this
outlook? shows the completed comparison; the active model remains unchanged.

The [accelerated historical next-candle test](HISTORICAL_NEXT_CANDLE_TEST.md)
completed 13 rolling windows and 49,415 targets in about 44 seconds of training
and scoring on 21 October. It improved probability error over frequency
baselines but did not establish reliable high-confidence directional calls.
The isolated runner is resumable and does not require continuous laptop uptime
or alter the active models, forward study or execution gates.

## 21 October: one automatic outlook

The default Quant panel is now **Automatic outlook**. Clients do not have to
switch between Live estimate, Saved at close and Research to assemble a view.
Those views remain under collapsed **Model diagnostics · advanced**, with an
explanation that updating, freezing and historical testing describe different
properties. None is presented as a trade confirmation or an execution model.

`forecast-outlook.js` applies a fixed, target-specific policy. Fresh PAXG 5m
completed-minute probabilities supply forming/next colour when available; a
fresh fitted close model supplies next colour otherwise, then an explicitly
labelled historical-scenario fallback. Chart ranges prefer the fresh fitted
close model, with the original frozen scenarios as a fallback. Each input must
match the market, interval, current parent and exact target timestamps. A range
and candle-colour estimate retain separate sources; probabilities are never
averaged and the largest displayed percentage does not select a winner.

The headline is **No clear edge** unless the specific target/phase has positive
historical evidence against its conditional accuracy baseline, a passing
probability-score diagnostic, at least 300 historical origins, a non-flat
probability of at least 70%, and no material fitted-model disagreement or
observed forward deterioration. Even a favoured colour remains experimental.
The 200-target forward deterioration check is a conservative UI veto, not a
statistical promotion gate; sample count alone never certifies a model. The
existing minute-4 historical gate remains closed, regardless of a small good
forward sample. No model was refitted or promoted by this interface update.

At the read-only audit before this release there were only 37–39 resolved forward
parent outcomes for each minute/target. These are insufficient to establish
reliable directional accuracy. Target-specific source and timestamp provenance
is available under **Why this outlook?**; full diagnostics and immutable forecast
records remain accessible. The default shows one next-candle verdict, distinct
forming-candle odds and an estimated close range, with level tools collapsed.
Replay, pinned history, stale inputs and delayed requests mask current forecasts.

This release changes only static interface files and tests/documentation. It
loads after a page refresh without restarting the collector or changing saved
forecast issues, numeric model artifacts, authentication or paper admission.

## 21 October: trained completed-minute model and clearer chart view

PAXG 5m now has a separate **Minute model** in the Live estimate panel. It uses
60 contiguous completed 1m bars before the parent candle plus the first 1, 2,
3 or 4 completed minutes of that candle. It predicts the forming candle's colour
and the next unopened candle's colour separately. It updates after a completed
minute, not on each tick. The original 3-second scenario estimate remains
available under **Scenario outlook & chart range**. No colour model is presented
as an exact OHLC or price-path forecast.

The registered experiment `minute-714467dc68fc4d1c929b` uses 334,228 cached
minute candles, 88,956 reconstructed prefixes and a purged final partition of
17,792 prefixes (4,448 parent candles at each phase). Parent candles remain
together across chronological boundaries. Earlier forward folds select a
regularized logistic model versus phase/current-colour conditional frequencies;
separate preceding data select calibration temperatures. The conditional
baseline receives its own calibration. No captured trade-side/depth history is
invented from OHLC, and no large ML library is imported by the running server.
The deployed compressed numeric artifact is approximately 6 KB and hash checked.

| Completed minutes | Forming colour accuracy | Conditional baseline | Next colour accuracy | Next baseline |
| --- | ---: | ---: | ---: | ---: |
| 1 | 57.8% | 57.8% | 45.8% | 47.0% |
| 2 | 65.6% | 64.2% | 45.7% | 47.0% |
| 3 | 72.9% | 71.3% | 46.1% | 47.0% |
| 4 | 80.0% | 82.5% | 45.8% | 47.0% |

These are three-class red/flat/green final-revision historical results, not a
prospective success rate or profit estimate. The experiment's next-candle Brier
scores improve modestly while raw colour accuracy is below the conditional
baseline; those different metrics must not be conflated. High forming-candle
accuracy near close is easier and does not establish a next-candle trading edge.
Each evidence disclosure also reports the fixed 70% selective threshold's
coverage and accuracy. No threshold was tuned on the final partition. The
probability-score research gate is only a retrospective diagnostic; an
"Experimental lean" remains unvalidated for trading. Minute 4 fails that gate.

`minute_forecasts` freezes the first valid issue at each parent/minute checkpoint.
`minute_forecast_outcomes` resolves forming and next targets independently after
their own closes. All five actual minute observations are required for each
colour outcome; missing minutes remain unknown. Scores are split by study,
target and minute. Restart reconstructions are excluded, and four phases of one
parent candle are dependent observations. Both tables are included in research
exports and consistent database backups. No duplicate raw candle history is
stored in this module. Historical reports and the existing model pointer remain
unchanged. Model inference is bounded to PAXG 5m with matching tick metadata;
stale prefixes, gaps, expired artifacts and substantial feature drift pause it.

The default overlay is a close-range corridor with a central estimate. Individual
representative scenario paths remain available through **Scenarios**. This reduces
clutter without turning a representative historical path into a promise. Minute
values hide during replay, pinned history and stale updates; evidence disclosures
stay open across automatic refreshes. Existing dark/gold chart styling is retained.

Runtime logs independently identified `/api/order-flow` aggregation occupying the
capture event loop for 2.7–3.1 seconds. That endpoint now uses a serialized worker
with an independent read-only WAL connection and consistent transaction. It does
not initialize a collector, record a restart gap or share the writer connection.
A bounded SQL deadline returns a retryable error on excessively expensive reads.
Other sources of network, host-sleep or server stalls are not ruled out.

Results: `artifacts/minute-forecast-v41-validation-20261021.json` and
`data/forecast-research/minute-714467dc68fc4d1c929b/report.json`.
The module remains research/paper only; live execution is disconnected.

## 20 October, later update: disconnect investigation and independent comparison

The reported 23:33 IST interruption did not restart the app: its supervisor and
process remained running. Logs contain 6–7 second event-loop delays. A subsequent
24-pair local/public login probe had no failures (maximum 0.391/0.447 seconds),
so that probe did not reproduce the user's exact outage. It does not prove a
specific network cause or guarantee that disconnections are eliminated.

A 45-second external stack sample found the statistics reader scanning the
large journal during normal operation. Although the scan had moved off the main
thread, it still competes for disk/cache on this memory-constrained laptop.
Exact transaction-maintained SQLite counters replace those periodic full scans.
The first migration counts each table once; later reads fetch four small rows.
Duplicate inserts do not inflate totals, and deletes decrement them. Existing
events and raw market evidence are retained.

The browser reconnects immediately on an online/visible event, aborts the old
poll, and discards its late response. Polling stays sequential and 401 still
requires sign-in. Offline and HTTP gateway errors receive distinct explanations.
A projection can also pause while quotes remain live when its own context is
stale or has too few comparable paths; **Quant · paused** and its reason now
explain that state. Quote freshness and the 15-second reconnect warning remain.

UTC timestamps, bounded slow-response history and an independent event-loop
watchdog record the stack during future stalls. They record no query strings,
credentials, request bodies or frame-local values. These changes reduce a known
source of background I/O and improve recovery/diagnosis; they do not make a
sleeping laptop or disconnected Wi-Fi into an always-on host.

### What the stronger-model experiment actually found

`ensemble-evaluation-plan-20261020.json` froze the comparison before downloading
new evaluation data. The v3 challenger adds a fixed equal-weight logistic/tree
ensemble to the earlier forward-fold candidate selection. It used the original
development cache and is **not published**. The existing v2 weights remain live.

The later 10–20 October final-revision dataset contains 2,880 five-minute and
960 fifteen-minute bars, with no missing requested slots. After causal context
and non-overlapping target-window filters, the comparison used 470 five-minute
and 225 fifteen-minute origins. Neither fitting nor selection used those outcomes.
This is a final-revision historical comparison, not receipt-time replay.

For next-candle colour, v3 selected the same logistic predictor and its results
were identical to the current model. Its changed 15m direction predictor was
worse. No accuracy improvement was established by replacing the model, so the
challenger was rejected for publication.

The current 5m model's later candle Brier score was 0.6033 versus the frequency
baseline's 0.6475 (6.8% relative probability-score improvement); raw three-class
accuracy was only 36.8%. The 15m scores were 0.5428 versus 0.5542, accuracy 45.8%,
with a Brier improvement interval crossing zero and fewer than 300 origins.
These figures measure different properties: probability-score improvement is
not a demonstrated candle-colour hit-rate or trading edge. The newer evidence
is shown in Research method details instead of relying only on older results.
Full fixed results: `artifacts/forecast-ensemble-evaluation-20261020.json`.

### Faster, correct forward validation

Each target now has its own immutable record in `forecast_targets`. A two-bar
result is scored 30 seconds after its own close, without waiting for a six- or
twelve-bar path. Missing candles stay unknown; restart reconstructions are
excluded. The panel's **Forward target checks** groups scores by exact model
version and target, and warns that successive origins overlap.

Research direction truth now uses the same ATR neutral band as the fitted label;
candle colour still uses one verified venue tick. The target schema is recorded
in new research model/run identities so corrected scores are not pooled with
earlier target definitions. Frozen predictions and earlier records are retained.

The next useful model experiment is a separately trained within-candle model
using historically observed minute prefixes, with its own later holdout. It
must beat these fixed comparisons before replacing the unvalidated live bridge.
Adding models without a measured improvement is not treated as progress in
accuracy. Live order execution remains disconnected.

## 20 October: isolated PAXG study and interactive scenarios

The **Research** view adds separately fitted PAXGUSD 5m and 15m candidates.
The existing live bridge and frozen analogue views remain distinct experiments.
No candidate changes paper admission, enables capture or authorizes live orders.

The downloaded cache contains 66,859 five-minute and 22,286 fifteen-minute bars,
approximately 232 days from February to October 2026. The study audits alignment,
OHLC, gaps and volume availability. Inputs are 60 completed contiguous candles;
features use past returns, range, volatility, candle location, provider total
volume and UTC seasonality. Captured trade sides, depth and open interest are
excluded until historical availability and completeness can be verified.

Three categorical candidates—unconditional frequencies, regularized logistic
regression and shallow histogram boosting—are compared in two forward selection
folds. Training ends at 65%, temperature calibration uses 65–80%, and the final
20% supplies retrospective test scores. Outcome windows are purged across every
boundary. Point forecasts compare last close with ridge regression; calibration
residuals determine the nominal 50% and 80% close intervals. Daily blocks supply
uncertainty estimates rather than treating every target as independent.

The first registered study sampled one within-hour phase. Version 2 rotates
origins by UTC day to include every candle position. Deployment verification
then found the venue tick is **0.01**, rather than the initially assumed 0.1.
The live tick guard blocked those initial bundles. The corrected study uses
the verified tick in both labels and its immutable configuration hash. Earlier
reports remain preserved but are excluded from the release's evidence.
**The corrected results reuse the same final period and are retrospective, not
a new untouched test. All promotion gates remain closed.**

Current report: `data/forecast-research/study-e56ea6033f2d1577322d/report.json`.
For next-unopened candle colour, the version 2 logistic candidates show:

| Frame | Test origins | Brier / frequency baseline | Relative Brier improvement | Three-class accuracy |
| --- | ---: | ---: | ---: | ---: |
| 5m | 1,110 | 0.5708 / 0.5943 | 3.9% | 44.3% |
| 15m | 1,100 | 0.5385 / 0.5422 | 0.7% | 48.4% |

Relative Brier improvement measures probability-score improvement. It is not a
trade win rate or profitability result. The 15m improvement interval crosses
zero, so its improvement is not statistically resolved by this diagnostic.
Direction models mostly remain close to their frequency baselines. Neither
result establishes an execution strategy.
New forecasts are frozen and scored prospectively in the existing journal,
separated by model version and by targets. Restart reconstructions stay labelled.

Research training runs in an isolated environment with one numerical thread and
below-normal priority. The app loads only small, hash-checked numeric JSON models;
it does not import scikit-learn, NumPy, Torch or pickle. Tick mismatch, stale or
gapped input, artifact corruption and substantial feature drift pause that
candidate. Research errors cannot terminate the original forecast/capture loop.
TimesFM/other foundation-model weights have not been benchmarked on this
low-memory laptop and no claim is made that a larger model improves these results.

### Reading and exploring the new projection

- Outer/inner bands show nominal 80%/50% close intervals at each horizon, not a
  simultaneous path guarantee. Research interval test coverage is in the record.
- Green/gold/red curves are intact historical representatives of up/sideways/down
  groups. Their shares are uncalibrated scenario frequencies. Optional candle
  outlines follow one intact path instead of combining unrelated OHLC medians.
- Select a client level/drawing, or **Pick target on chart** and optionally
  **Pick invalidation**. Esc cancels. These actions explore prices without adding
  a drawing, changing a client level or submitting an order.
- Reach shares start at the next unopened interval. If target and invalidation
  occur in the same OHLC candle, ordering stays ambiguous. Missing intervals and
  fills are never invented. Research uses its saved reference, not the live quote.
- Hover future intervals for range/direction details. Load a frozen issue record
  to compare the original projection with actual closes without rewriting it.
  Live projections remain suppressed during replay.

### Risk and deployment preparation

`POST /api/quant/risk-preview` is an authenticated, read-only dry run. It requires
declared account equity, peak equity, loss/open-risk/exposure budgets, contract and
margin units, lot rules, fees/spread/slippage, and fresh matching market quotes.
Quantity is limited by each declared budget and rounded down to the lot step.
Missing assumptions, stale prices or invalid geometry block the scenario. The
inputs are not broker-verified account state; a passing calculation still returns
`execution_eligible: false`. It does not reserve risk, persist orders or enforce
live account limits.

`deploy/VPS_MIGRATION.md`, `deploy/candlex.service` and the environment example
prepare a single-process Linux deployment. No VPS has been provisioned or
migrated. Windows MT5 requires a separate bridge. Reboot, network recovery,
consistent SQLite/account backup and tunnel cutover checks precede migration.
Backups now include the small numeric model bundles and study reports separately
from source and SQLite archives; private access data retains its existing backup
procedure.

Next promotion work: gather a genuinely new prospective period; review scores,
calibration and stability by model/target; benchmark any new feature/model on
later untouched data; then evaluate a costed paper strategy with broker-verified
risk and execution simulation. No accuracy or profit target is assumed.

## 20 October: live estimates and responsiveness update

The chart now has separate **Live estimate** and **Saved at close** views.
Live requests run automatically every three seconds with an eight-second timeout,
automatic retry, stale-input masking, market-switch cancellation and preservation
of the last successful record during transient errors. A fresh price can change
an estimate; a saved forecast is never revised to match the outcome.

`live-bridge-v1` conditions the original historical scenario endpoints on a
fresh traded mark and elapsed bar fraction, using an explicit Gaussian bridge
likelihood. This is an assumption about unobserved intrabar behaviour, **not**
recovered tick history or a calibrated next-candle classifier. Historical samples
are available before the issue time. Effective scenario counts below eight,
outlying moves, stale marks, clock/capture blocks and mismatched forming intervals
pause estimates. Weak categorical smoothing avoids tiny-sample 0/100% readings;
it is not calibration. Separate forming-candle and next-unopened-candle colour
estimates avoid conflating two different targets.

The worker saves at most one live checkpoint per market/interval/origin: the
first fresh observation between 50% and 65% elapsed. Skipped/stale intervals
produce no fabricated checkpoint. Checkpoints use the existing compressed
forecast journal, record mark timestamps, source boundary and context hash,
and are resolved prospectively against later recorded closes. Scores are grouped
by model version; close-model diagnostics cannot validate the live estimator.
Restarts remain separately labelled. Neither model is promoted to execution.
Calibration needs disjoint preceding calibration data, followed by a prospective
test; see the [primary calibration documentation](https://scikit-learn.org/stable/modules/calibration.html).

The chart defaults to an anchored median scenario and close-range fan. Ghost
OHLC is optional. Only the next candle's interval expands autoscale, so distant
tails do not flatten actual candles. The panel shows green/red/flat together,
the exact target interval, range, input timestamp and baseline-evidence status;
method details and paper-plan explanations expand on demand.

The disconnect investigation timed existing read-only archive counts: about
2.1s for 4.45 million raw messages, 8.2s for 3.44 million events, and another
1.1s for features/issues on this laptop. They previously ran synchronously in
the chart request every 30s. They now run on a separate read connection in a
background task every five minutes. Chart requests only read the cached counts.
Candle-series version counters also replace repeated full-window hashing,
including invalidation for revisions in the middle of a window. Historical
forecast diagnostics are cached for 15 minutes. Failed forecast jobs retry the
same input rather than marking it successfully processed.

The connection indicator accepts successful live snapshots as server contact,
instead of declaring disconnection solely because a full context request is
delayed. Full context polling is reduced to every five seconds; live polling is
unchanged. Actual missing responses still trigger a reconnecting warning and
age market data normally. Protected health responses include event-loop delay,
slow-packet count and queue depth, so future stalls can be distinguished from
feed or tunnel failures. These fixes do not prevent laptop sleep, power or Wi-Fi
outages; an always-on host remains an infrastructure requirement.

Remaining stages below—larger holdouts, independent calibration, validated
order-flow features, account risk and supervised execution—are not represented
as completed by this interface/reliability update.

### Partial-bar diagnostic

`python -m gold_observatory.forecast_live_benchmark --tick 0.1 --output <new-file.json>`
provides an isolated, read-only comparison using up to 3,000 cached 1m candles.
It constructs complete 5m bars, then supplies only the first three observed
minutes of the forming bar at each fixed origin. It compares live estimates,
the frozen close model, unconditional frequencies, last completed close and
the observed partial-bar last price. This tests the conditioning assumption
against actual recorded minute prefixes rather than invented intrabar paths.
Availability at interval end is explicitly assumed for this final-revision
diagnostic; this is not an as-received historical execution replay.

The initial PAXG check (`artifacts/quant-live-partial-paxg-20261020-v2.json`) used
21 eligible origins / 63 horizon targets. Live mean absolute close error was
3.3286 USD, the frozen model 3.3005, and last partial-bar price 3.0370. Live
direction Brier was 0.5514 versus unconditional 0.5341. It **did not establish
an improvement** and is not promoted. No parameters were retuned against this
sample. The live panel explicitly says no demonstrated edge. Prospective
checkpoints, independent calibration and a larger held-out period remain
necessary before making accuracy or trading claims.

Implemented 20 October 2026. The existing workstation remains the interface;
**Quant** in the main chart toolbar opens the new research panel. Forecasts run
on the server without needing a browser. PAXGUSD and BTCUSD native 1m, 5m, 15m,
1h, 4h and daily intervals are supported when their context is sufficient.

This release implements a forecast experiment, immutable issue/outcome records,
historical diagnostics, a chart overlay and access to the existing independent
paper engine. It does not implement a validated institutional strategy, account
allocation, a broker execution connector or live trading. Forecasts do not change
paper admission rules or enable paper capture. Existing cost profiles apply.

## Reading the projection

- Outlined ghost candles now follow one intact representative historical path.
  They are distinguishable from actual candles and are not a promised sequence.
- The dashed path joins point forecasts: median closes in the original views,
  or selected ridge/last-close predictions in Research. The shaded area spans
  nominal 80% close intervals at each horizon. This is not an 80% simultaneous
  path guarantee; research retrospective coverage is reported separately.
- **Next unopened candle green** means projected close above projected open by
  more than one venue tick. Red and flat are the complementary categories.
- **Close above reference in six bars** uses the last completed close as its
  reference. This is a different question from candle colour.
- Closed candles arrive after their end time. The immediately following interval
  has usually already opened. That partially elapsed interval is not called an
  unseen next candle: the UI selects the first interval unopened at issue time.
- Quantiles/frequencies are experimental, not calibrated trade probabilities.
  Normal drawing colours, theme and the chart's timezone continue to apply.

Live projections are suppressed in replay and when the chart is pinned to old
history. **Forecast record & scores** can explicitly load an earlier issued
projection over subsequent actual candles. **Return to latest forecast** exits
that review. No retrospective forecast is generated for an old candle.

## The initial baseline

`analog-ohlc-v1` is a small, deterministic empirical model requiring no ML
dependencies. At most 600 available, complete candles are considered. Every
historical state uses a contiguous 20-bar context: five/twenty-bar movement,
body and close location, scaled by true range observed at that origin.

The nearest eligible origins contribute intact six-bar OHLC paths. Selection
separates historical outcome windows by at least six bars, with 24–48 neighbours.
This reduces overlapping labels; it does not make market regimes or contexts
independent. Paths with missing intervals are excluded; missing rows are not
interpolated. Volume, estimated buy/sell pressure and incomplete order books do
not silently become verified order-flow features.

All input candles must be received and complete by the issue time. The saved
record contains input-window hashes, the final context IDs, source-journal
sequence boundary, model parameters, reference, sample origins,
projection, tick size and issue time. A revision cannot rewrite an already issued
forecast. An additional model version creates a distinct experiment.
The input sequence boundary, availability cutoff, time bounds and hashes allow
the existing append-only event journal to supply the full input window; repeating
600 event identifiers in every minute's record is avoided. Worker checks skip
unchanged windows until a new candle/context or a due outcome arrives.

`forecast_runs` and `forecast_outcomes` reside in the existing journal, compressed
with gzip. Normal SQLite backups include them. Research exports decompress them
to verifiable JSONL. No duplicate raw book or trade history is created. Worker
calculations run outside the capture event loop. Failure blocks that forecast
experiment and is logged, rather than terminating live capture.

## Measuring results

The frozen two-, three- and six-bar targets are scored using later recorded
closed candles. Metrics include three-category Brier score, candle-colour Brier
score, unconditional baseline score, absolute close error against last-close
error, interval coverage and probability-bin observed frequencies. Smaller Brier
and error values are better. Missing required candles produce an unknown outcome.

Outcomes reconstructed after a process restart are labelled and excluded from
the forward score summary. History summaries describe only the displayed recent
records. Successive live origins and horizons overlap; target counts must not
be reported as independent sample counts. These outcomes do not establish fills,
stop/target ordering, fees, funding, cash returns or executable profitability.

The bounded walk-forward diagnostic uses up to 36 fixed, six-bar-separated
origins on final stored revisions. At each origin it sees only earlier context
and training outcomes already completed at that origin. This is historical
reconstruction, not a claim that the historical data was received promptly.
No parameter search, automatic promotion or untouched final holdout is included.

## Foundation-model comparison

Reviewed the primary sources on 20 October 2026:

| Candidate | Suitability for Candlex |
| --- | --- |
| [TimesFM 2.5](https://huggingface.co/google/timesfm-2.5-200m-pytorch) | Apache-2.0 weights; 200M parameters; point/quantile forecasts. An optional isolated comparison runner is implemented. |
| [TimesFM 3](https://github.com/google-research/timesfm) | Native multivariate targets/covariates. Downloaded pretrained weights are non-commercial/non-production. Not loaded in this client deployment. Authorized Google Cloud services have a separate commercial route and cost decision. |
| [Chronos-2](https://huggingface.co/amazon/chronos-2) | Apache-2.0; multivariate/covariate candidate for a subsequent comparison. No runtime integration or benchmark result claimed. |
| Current analogue, unconditional frequencies and last close | Lightweight baselines required to establish incremental value. Attractive visuals are not evidence of advantage. |

Calendar covariates can be known in advance. Future returns, volume, order-book
state, realised macro figures and revised news cannot be supplied as known future
covariates. Foundation-model pretraining overlap is another uncertainty; freeze
checkpoint revisions and require prospective evaluation after the model release.

### Optional offline runner

The standard-library baseline needs no installation:

```powershell
C:\Python312\python.exe -m gold_observatory.forecast_benchmark --instrument delta:PAXGUSD --frame 15m --tick 0.1 --model analog --output artifacts/my-new-comparison.json
```

Use a new output filename; results are never overwritten. Tick size must be
verified against current venue specifications. The command reads up to 600
candles from the downloaded cache; insufficient history is reported explicitly.
Use `--archive data/observatory.sqlite3` to compare the saved live journal instead
of the download cache, for example where BTC has not been downloaded separately.

TimesFM is deliberately absent from live dependencies. On a machine with enough
free memory, create an isolated environment, install a compatible PyTorch build
and `timesfm[torch]==2.0.2`, and verify the vendor API before use. Run:

```powershell
<ml-python> -m gold_observatory.forecast_benchmark --instrument delta:PAXGUSD --frame 15m --tick 0.1 --model timesfm25 --revision <40-character-checkpoint-commit> --allow-download --output artifacts/my-new-timesfm-comparison.json
```

Without `--allow-download` only locally cached model files can be used. The
default cache is `data/model-cache`; do not copy multiple checkpoint caches.
The runner is CPU-limited to two PyTorch threads, uses at most 512 context bars,
and never runs inside the app. Model forecasts are evaluated as close forecasts;
independent close quantiles are not turned into a fabricated OHLC candle or
trade-success probability. Reports record model revision, package versions,
data hash, chronological origin results and baseline errors. They cannot promote
a model. No TimesFM/Chronos inference result is claimed unless that command runs.

### Initial local checks

The fixed 24-origin / 72-target diagnostic on saved data produced:

| Data | Analogue mean absolute error | Last-close mean absolute error | Nominal 80% close interval coverage |
| --- | ---: | ---: | ---: |
| PAXGUSD 15m downloaded cache | 6.4032 USD | 6.2653 USD | 81.94% |
| BTCUSD 15m live archive | 120.9505 USD | 110.6042 USD | 72.22% |

Reports: `artifacts/quant-paxg-15m-20261020.json` and
`artifacts/quant-btc-15m-20261020.json`. These small diagnostics do not establish
edge; the analogue did not beat the last-close forecast on average absolute
error in either sample. It remains an explicitly unvalidated research baseline.
Forecasting quality and trade profitability require separate evaluation.

At the resource check this laptop had about 420 MiB of physical memory free.
No foundation-model package, checkpoint or large ML dependency was installed;
the optional TimesFM adapter has not been exercised against real weights.
An isolated machine with adequate memory is the next comparison environment.

The module passed causal/future-data, gap, persistence, restart, scoring, export,
API and optional-runner tests, existing core/chart/replay/paper regressions, and
DOM/canvas interaction tests. A separate localhost-only synthetic-data preview
verified the popup, forecast fan, outlined candles and focus action in a real
browser without logging into or changing the client account. Its screenshot
is an interface test, not a market-performance demonstration.

## Next engineering stages

1. Audit captured-trade deduplication, quantity units and reconciliation against
   venue totals. Add verified sequence/gap-aware flow features as separate model
   experiments, with price-only fallback and explicit capability requirements.
2. Expand the experiment registry: simple statistical and tree models plus
   eligible foundation models, predeclared targets, chronological train/validation,
   purged overlapping labels and an untouched final test interval. Preserve every
   tried variant and failure. Calibrate on separate preceding data and report
   uncertainty, drift, calibration and economic value after realistic costs.
3. Test target-before-stop and no-hit outcomes with data sufficient to establish
   barrier ordering. Separate scalp, intraday and swing models. Freeze each
   candidate's entry condition, expiry, invalidation, exit policy and rationale.
4. Implement account-level risk independent of forecasting: size, position and
   correlated exposure, margin, liquidity, daily loss and drawdown limits.
   Resolve conflicting horizons explicitly. Forecasts cannot modify risk limits.
5. Build execution in its own supervised service: durable order intents, unique
   IDs, acknowledgement reconciliation, partial fills, protection orders, restart
   reconciliation and a defined disconnect policy. Test against venue testnet,
   shadow decisions and paper scenarios before any limited live rollout.
6. Deploy capture and execution on an always-on host with tested recovery and
   monitoring. Heavy training/inference runs separately from the chart and feed.

Live execution remains a separate, explicit enable decision after the relevant
research, data, risk and operational gates are satisfied.

## 21 October: richer minute probability models

The PAXGUSD 5m minute model now uses 65 inputs, four hours of context, shallow
boosted trees and a tree/logistic ensemble, selected on earlier purged folds.
It lowers probability loss on a separate later comparison, but next-candle
direction is still unproven. The existing edge gates are unchanged. See
[the complete v2 evaluation and recovery notes](FORECAST_MODEL_V2.md) for exact
scores, limitations, versioned artifacts and rollback.

## 21 October: sampled-flow challenger and fixed future validation

The next stage audits checked sampled depth and captured trade receipts, fits a
separate next-candle challenger, and records prospective same-input controls.
The initial 102-target test did not justify promotion. A registered 30-day test
now controls any later directional qualification; the current price model stays
active while evidence is collected. See [the flow study notes](FORECAST_FLOW_STUDY.md).

## 21 October: Jev review and an actual external-model comparison

Reviewed Jev, Kronos, Chronos and existing quant research frameworks. Jev's
structured-decision evaluations do not establish next-candle price accuracy.
A pinned Kronos-mini screen ran locally on 1,183 matching PAXG next-candle
targets: 39.90% accuracy, against 48.52% for the earlier research ensemble.
Its close-price error and interval coverage also failed to justify replacement.
The live model remains unchanged. See [the external-model review and full results](EXTERNAL_FORECAST_MODELS.md).

## 21 October: spot/flow inputs and Chronos-2-small

Added a checksummed, separate public PAXG spot research cache and tested 24 new
cross-market inputs. On 49,319 matched next-candle targets, accuracy was 46.83%
against 47.26% for the price-only control. The 564 more confident calls were
53.55% correct, with an adjusted lower bound of 44.28%. Actual Chronos-2-small
inference also failed to beat matched classic models. The attempted older
independent test predates the Delta product's launch and is recorded unavailable.
No model was promoted. See [the complete cross-market attempt](CROSSMARKET_FORECAST_STUDY.md).
