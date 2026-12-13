# Published-flow input audit and next hypothesis — 21 October 2026

The current experiments have **not established reliable next-candle direction**.
This change improves the inputs available for one later, narrowly defined test.
It does not replace the client forecast or enable orders.

## What the audit found

The label-free audit sampled a fixed calendar grid: fifteen minutes every six
hours, from 8 October 00:00 UTC to 21 October 15:00 UTC. Empty/offline periods
were included, rather than selecting only healthy sessions. There were 55 windows
covering 825 minutes. The read-only audit completed in 3.55 seconds without a
truncated query or a whole-archive scan.

- Twenty windows contained any checked depth; eleven had at least 80% sampled
  depth availability under the declared eight-second hold rule.
- Mean sampled depth availability across the grid was 29.13%. This includes
  offline/uncaptured periods; it is not a measured exchange outage rate.
- There were 2,385 saved states. Between saved states the observed sequences
  advanced through 15,628 additional published updates. Saved adjacent transitions
  represented about 13.14% of those positive sequence steps. This measures the
  limitation of the sampled archive, not proven transport packet loss.
- There were 6,170 recorded trades, no identical fingerprint excess in this grid,
  seven interruption markers, and seven windows with trade timing flags.
  Unsequenced trade identities still cannot be certified by these checks.

The original journal remains unchanged. The artifact includes per-window row
hashes, cadence, timing, volume comparisons where final minute totals exist,
empty periods and quality flags. It is a sample, not a census of all history.

## Compact collection from the existing public feed

The book adapter already checks each received `ob_updates` sequence and CRC.
The optional PAXG research recorder now observes those validated publications
before chart sampling. It adds no WebSocket subscription and saves no additional
full-book arrays. Delta publishes changes at intervals; this is still not every
individual exchange order submission, cancellation or execution.

Ten-second receipt-time bins retain:

- Signed top-of-book queue change, normalized net change and absolute activity.
- Publication-weighted depth imbalance, spread, first/last mid and sequence counts.
- Received buy/sell/unknown quantities, receipt counts and identical-print flags.
- Event/receipt timing, clock check, stream segments, restart/interruption markers
  and source-code hashes for each recording session.

Equal unidentified trades are kept and flagged, not silently removed. Net queue
reductions are not labelled cancellations, hidden stops or spoofing. Within-bin
statistics do not reconstruct every intervening price path.

The separate database is `data/flow-telemetry/observations.sqlite3`. It has a
256 MiB cap and a bounded 256-record buffer. The writer works off the capture
event loop; an observer/writer/size failure stops only this optional recorder.
It never deletes research history automatically. `status.json` records its state;
an old timestamp must not be interpreted as a live health check. Set
`GOLD_FLOW_TELEMETRY=0` before starting the backend to disable collection.

The recorder resumes with a new session after each app restart. It collects when
the laptop is online; continuous twenty-day laptop uptime is not required to
retain those inputs. Offline intervals remain missing and reduce usable evidence.
The current separate flow trial's original fixed-window coverage rules are not
relaxed or reset by this recorder.

## Fixed candidate and causal boundary

The hypothesis is that published queue changes plus received aggressor pressure
improve next-candle colour over identical price inputs. Fifteen fixed features
use 30-, 60- and 180-second lookbacks: net normalized queue change per second,
absolute activity per second, publication-mean imbalance, received trade-size
imbalance and log received quantity.

The target remains the next unopened five-minute candle's own close versus open,
with the 0.01 neutral band. The checkpoint is four minutes into the preceding
candle. A conservative ten-second lag uses its first 23 completed receipt-time
bins. Payloads must actually have committed before the checkpoint. The writer
stamps availability after the payload transaction commits; a crash before that
stamp leaves the record unusable. Future receipts/events, partial bins, gaps,
overlap, unknown clocks and problematic timing are rejected.

The later candidate is one regularized multinomial logistic model with C=0.1,
compared with the identical price-only estimator and a training-frequency
baseline. Prior calibration alone may choose among fixed temperatures. No feature
subset search, deep-model sweep, post-test threshold change or repeated test until
passing is planned. Price inputs and target dates must match across controls.

The saved hypothesis binds these sources, feature names, audit and incumbent
manifest hashes **before this new collection is activated**. It is a hypothesis
and data protocol, not a registered fitted-model confirmation. After a label-free
availability audit, training/calibration/confirmation dates must be frozen before
fitting. Model weights and an independent future outcome window must then be
registered before scoring a confirmation. Sparse or failed development evidence
stops this hypothesis; it cannot justify a client directional call.

This does not promise an accuracy improvement or a qualification date. It also
does not establish profitable execution or an exact future price path. The
existing candle-only later-download check remains available for its own earlier
candidate without continuous laptop uptime.

## Activation and validation

The saved hypothesis is `published-flow-157f2a37f613632fd4cd`. It was registered
before the backend reload. Sixty-five affected tests passed, including provider
hooks with synthetic checked/corrupt depth, observer failures, post-commit
availability, future-input rejection, gap/reset behavior, bounded storage and
existing forecast/evidence regressions.

After the reload, both local and public login pages returned HTTP 200 and genuine
PAXG depth/trade receipts were fresh. The recorder was collecting without errors.
Its latest checked ten-second bin contained 37 book publications/transitions and
40 trade receipts with no input flags; this is capture validation, not a scored
prediction. The new sidecar was 32 KiB at that early check; this is not a daily
growth estimate. Both live model manifests and all six source files bound to the
existing flow trial matched their original hashes. No experiment was reset.

The postflight artifact is
`artifacts/published-flow-157f2a37f613632fd4cd-validation.json`.

## Check whether inputs are ready for development

The label-free readiness command checks the frozen hypothesis/source/control
hashes and the original receipt-time flow bins. It reconciles their first three
full minutes against the latest complete venue-volume revisions **already
received by the checkpoint**. Downloaded later revisions and future target
candles are not read. The fixed quantity ratio is 0.8–1.1, with at least three
captured trade receipts. This is an input filter, not proof of a complete tape.

The saved readiness policy requires 2,000 usable origins and fourteen UTC dates
with at least fifty usable origins each before freezing development dates. These
are conservative engineering minimums, not a power calculation or promised
qualification date. Sparse days do not count just because time elapsed. The
separate confirmation requirements in the hypothesis remain unchanged.

The first completed readiness audit checked four parent periods: three passed
flow checks and volume reconciliation; the incomplete startup period was rejected.
That is insufficient for development. Seven new tests passed, covering receipt
cutoffs, exclusion of target candles, missing volume, revision provenance, exact
comparison intervals, frozen policy and calendar-spread requirements. The initial
report is `artifacts/published-flow-readiness-20261021-initial.json`; the immutable
policy is stored alongside the hypothesis as `readiness-policy.json`.

```powershell
C:\Python312\python.exe -m gold_observatory.published_flow_readiness `
  --output artifacts/published-flow-readiness-check-1.json
```

Use a fresh report name on each run. The command performs no training and changes
no live model. If its count minimums are reached, it reports only that development
dates may be frozen. The full price-feature context still needs validation before
fitting, and independent future performance must still be evaluated. No recurring
checker, automatic training job or new confirmation window was created.

## Reproduce the audit

```powershell
C:\Python312\python.exe -m gold_observatory.flow_capture_audit `
  --start 2026-10-08T00:00:00Z --end 2026-10-21T15:00:00Z `
  --cache data/candle-downloads/history-cache.sqlite3 `
  --cache data/forecast-minute-evaluation-20261021/history-cache.sqlite3 `
  --output artifacts/flow-capture-audit-recheck.json
```

Use a new output path; existing evidence cannot be overwritten. A later archive
may contain additional late receipts, so compare row hashes and availability,
not only aggregate counts.

Primary references: [Delta's public feed specification](https://docs.delta.exchange/#ob_updates)
for published sequence/CRC semantics, and [Cont, Kukanov and Stoikov](https://arxiv.org/abs/1011.6402)
for top-of-book flow motivation. The latter studies short-interval price impact;
it does not prove a predictive edge for the next unopened PAXG five-minute candle.
