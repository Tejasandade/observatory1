# PAXG 15m cost-aware paper candidate

This is an independent prospective experiment with its own portfolio and ledger.
It does not replace existing signals, send Telegram alerts, reserve account risk
or enable broker execution. Its historical motivation is the previously inspected
54-trade PAXG 15m higher-frame/cost result. Those trades are development evidence
and cannot enter the new prospective sample.

## Frozen strategy

- Delta PAXGUSD native 15m candles generate the existing structural setups and
  closed follow-through confirmation. Stops, objectives and chase bands stay
  frozen under the original engine rules.
- Four contiguous completed 1h closes must align with the trade. The exact
  observations freeze when confirmation becomes known; a later hourly revision
  or late delivery cannot improve that decision retrospectively.
- Additional round-trip cost is fixed at 1.25 quoted price units, minimum net
  reward/risk at 1.5, and cost no greater than 25% of price risk. Bid/ask spread
  enters sampled fills. Product tick size is captured at registration; a change
  pauses qualification. Funding and actual broker execution remain unverified.
- The first qualifying fresh post-confirmation quote can admit a paper trade
  within the original 120-second window. Quotes must pass the existing timing,
  price-grid, geometry, spread and chase rules. Exits use the observed opposite
  quote side, with a maximum 16 × 15m holding period.
- The input source is the existing journal's checked full-book snapshots, sampled
  roughly every five seconds. These are projected explicitly to top-of-book
  quotes with original source references. They do not reconstruct intrabar fills.
  An observed gap over 15 seconds or process interruption leaves the paper path
  unknown. Historical/context bootstraps cannot create paper entries.
- A rejected entry releases this experiment's portfolio to consider later setups.
  Filtering the original portfolio's completed trades would be a different test.

## Prospective protocol and review

Registration is create-only and records the source-journal boundaries, code
hashes, product snapshot, costs and rules before included outcomes. The ledger
binds to that complete protocol. Recomputing a changed protocol checksum cannot
relabel an existing experiment. Code changes pause this candidate; prior evidence
is retained rather than silently restarted under a revised rule.

The publisher records a conservative first-observation time when the live product
record has no acquisition timestamp; it does not invent an original fetch time.
That time stays stable for an unchanged specification, and the underlying runtime
product record is not rewritten. Registration also checks the running worker's
loaded-code identity against the code being registered. Source changes made after
the worker loaded require a reload before an experiment can begin.

Collect the **first 100 admissions**, or stop opening positions after **365 days**,
then follow the final admitted positions to their known or interrupted outcome.
This is an outcome-blind sample boundary, not a promised time to profitability.
Collection stops after its final review state, preventing indefinite ledger growth.
Restarting a completed experiment opens its recorded results without beginning
another sample or requiring a new market connection.

The research gate requires at least 95 resolved paths, 60 distinct UTC entry days,
95% path resolution, 95% observed runtime/checked-book-source coverage, realized
paper drawdown no greater than 10R, a positive adjusted day-clustered lower bound
on net expectancy, and positive doubled-additional-cost sensitivity. Final bounds
use 10,000 fixed-seed UTC-day resamples and a three-test adjustment. Small samples,
open windows and failed criteria remain explicit. The thresholds define a research
review; they do not guarantee power, independence, broker fills or profitability.
There is no interim promotion and no automatic trading permission after a pass.

## Evidence and future trade-quality models

Native closes, quote projections, observation times, source references, metadata
and evaluation ticks enter an input hash chain. Inputs are marked complete only
after their resulting updates commit. An unfinished input cannot receive a replay
verification. Fresh source/clock failures pause the experiment independently of
the live chart, existing signal engine and alerts.

News publication/schedule context is captured with each input and frozen with
admission evidence. It is reference context: per-account news/risk approval remains
the existing signal gate's responsibility. Replay uses captured context, so later
news-cache refreshes cannot alter an old decision record. No sentiment or surprise
probability is inferred from RSS.

The verifier replays the recorded inputs into a separate in-memory store and
compares every resulting trade/state update. It does not open the production
market journal. This checks arithmetic and internal provenance, not externally
attested market authenticity or actual execution.

The export command produces trade-level examples with frozen confirmation
features, higher-frame context, costs and observed outcomes. Stopped/target paths
can label target-before-stop; time exits and interrupted paths remain censored
for that target. Rejected setups receive no hypothetical profitable label. No
classifier, calibrated probability or expected-return model is fitted from this
small sample. These outputs remain unset until adequate independent evidence
supports estimation.

```powershell
python -m gold_observatory.paper_candidate_service --register
python -m gold_observatory.paper_candidate_service --verify
python -m gold_observatory.paper_candidate_service --export artifacts/UNIQUE-EXAMPLES.json
```

The plan is `artifacts/paxg15m-candidate-v1/protocol.json`; the separate ledger is
`data/paper-candidate/paxg15m-v1.sqlite3`. Existing source files and the market
journal are not rewritten by collection. The worker runs inside the supervised
application with bounded projections, small source reads and no extra provider
requests. The application must remain running to observe new outcomes. An
always-on host is still needed for continuous collection while the laptop sleeps.

## Interface and verification

Open `/paper-candidate`, also linked from Signal results. It refreshes the paper
state, recorded returns, coverage, pending review criteria and trade ledger
automatically, including paused/stale source state. It has no configuration or
execution form. The original Candlex visual style is retained.

Focused verification covers causal/frozen context, cost and quote rejection,
entry deadlines, independent portfolio behavior, restart/gap unknowns, fixed
sample stopping, completed-sample restart, read-only source access, source identity,
protocol/ledger binding, censored export labels and exact replay after news-cache
changes. Synthetic desktop/mobile browser proof is retained in
`artifacts/paxg15m-candidate-ui-20261102`; no real message or order was sent.
The broad affected suite passed 143 tests. After the live metadata and loaded-code
checks were added, 84 focused candidate/access/runtime/signal tests passed; these
counts overlap.
