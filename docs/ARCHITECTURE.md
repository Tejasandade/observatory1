# Version 0.15 private delivery foundation

The market journal/decision rules are unchanged. Optional private mode gates all
workspace and stream reads with owner-granted sessions; write permissions are
explicit by role and session revocation terminates open SSE streams. Access
credentials/audit use a separate private SQLite database, outside research export.
The server still binds loopback. Forwarded identity headers grant no authority.
Each instance is one shared private workspace, not a tenant-aware multi-client
application. Gateway MFA/Access validation and external hosting are preparation,
not a completed deployment. See [delivery boundaries](CLIENT_DELIVERY.md).

# Version 0.14 independent decisions

The existing single-writer event journal now feeds `AutonomousEngine` alongside
the descriptive analyst and the separate `EntryAssistant` client-thesis module.
Eligible closes produce immutable shared evidence and frozen setup state;
fresh post-decision quotes drive candidate gates and optional cost-scenario
paper paths. Setup transitions and cost-profile revisions are append-only.
SSE publishes current previews without committing forming-bar confirmations.
History/evidence are fetched on demand; live memory retains ongoing setups only.
No language model, order endpoint or model-promotion shortcut is introduced.

XM demo and Delta BTC have independent experiments. Tiingo/PAXG remain separate
context and retain their older, labelled legacy paper diagnostics. The prior
empty prediction UI is replaced by conditional hypotheses; statistical model
validation remains unavailable. See [exact rules](INDEPENDENT_ENTRY_ENGINE.md).
Schema 5 exports include decision evidence and audit records. Portable client
terminal profiles and full decision-state replay are remaining work.

# Version 0.2 additions

The original architecture record below is retained for provenance. Version 0.2
adds a locally vendored chart renderer, append-only drawing revisions, a closed-bar
MTL annotation module and an independent paper-decision state machine. The paper
engine observes newly ingested closed bars and fresh same-market quotes. It is
never replayed as if backfilled history were live decisions. Process restarts
suspend unresolved paper plans. Source/DB baseline backups precede changes.

A separate historical database and command-line importer/evaluator keep diagnostic
research workloads off the live database. Research reports carry input and code
hashes and retain all tested scenarios. The API reads the latest report; it has
no endpoint to promote a model or send broker orders. See V02_RESEARCH.md.

Tiingo tasks share an account request budget and cooldown. Windows DPAPI stores
the optional key; only the launcher decrypts it into the server process environment.
The browser receives neither credentials nor authentication headers.

---

# Architecture decisions — first vertical slice

Decision date: 3 October 2026. The complete 3,061-line project context and the
entire initial directory were inspected before implementation. Only the context
document existed; there was no Git repository, application, tests, secrets,
dependency manifest, database or Pine source to reuse.

## Selected boundary

```text
Public Delta REST + public WS          Optional Tiingo REST
          |                                   |
          +------------ adapters -------------+
                            |
                 bounded awaited message queue
                            |
                 raw JSON journal (SQLite WAL)
                            |
              schema / time / price validation
                            |
                normalized immutable events
                            |
              deterministic bounded projections
                            |
              versioned feature revision journal
                            |
        local FastAPI snapshot API -> browser workstation

Manual zones -> separate append-only context log -> overlay
Journal -> consistent export -> checksum + replay verification
```

The single writer orders ingestion, contains concurrency risk and makes replay
straightforward. Provider workers run independently; a slow client cannot stop
capture. A bounded awaited queue provides backpressure; it never silently drops
observations. SQLite writes are synchronous and low-volume by design; this is
not a tick-scale distributed ingest architecture. Measure event-loop latency
before moving to a writer thread/process and columnar archive.

## Departures from the proposed vision

1. **Persistence is foundational.** Deferring historical storage would discard
   the first-arrival times and revisions needed for honest research. Raw JSON,
   normalized observations and feature revisions are captured immediately.
2. **One small application.** Python/FastAPI, SQLite and local browser assets
   are adequate for the measured demo workload. No Kafka, separate database
   cluster, React build, microservice fleet or ML dependency is justified yet.
3. **Public derivative feed first; optional spot adapter.** An actual accessible
   venue demonstrates the full pipeline without inventing credentials. This
   does not redefine PAXGUSD as XAU/USD or claim it is the best gold proxy.
4. **Authoritative closed candles.** REST candles supply explicit interval
   starts. The newly documented Delta WS candle format exposes a publish time
   without an unambiguous interval start; silently flooring that timestamp
   could put delayed data in the wrong bar. Only book/trade streaming is used.
5. **Snapshots before incremental book reconstruction.** Top-depth snapshots
   need no fragile locally reconstructed sequence. Incremental depth requires
   gap detection, checksums and resynchronization, which should be a separately
   tested addition. Snapshot imbalance is descriptive resting size only.
6. **Measured range rejection, not institutional liquidity.** A bar exceeding a
   prior range and closing inside it is observable. Hidden stops, absorption,
   manipulation or institutional intent are not established by these feeds.
7. **Prediction remains empty.** “Unknown edge” differs from a statistically
   supported finding of no edge. Neither probabilities nor an actionable
   buy/sell checklist is manufactured from untested rules.
8. **All horizons use one calculation.** Scalp uses 1m/5m; intraday 15m/1h;
   swing 4h/1d. These are labelled descriptive summaries, not weighted votes.

## Time, revisions and reproducibility

- Candle intervals are half-open `[start_us,end_us)` in UTC. Closed bars are
  admitted after a five-second finalization buffer. This is a conservative
  ingestion rule, not a claim that a provider can never revise a closed bar.
- `event_us` describes market time; `received_us` records when the response was
  received locally. `available_us` is the maximum receipt time of all feature
  inputs. Processing/commit delay is not yet an execution-latency model.
- Identity includes provider, channel, instrument, timestamp and payload;
  repeated candle observations are idempotent. Content changes produce new
  revisions; an A → B → A correction also gets a distinct internal revision.
- Input-event IDs, feature/detector versions and parameters are stored with each
  feature. A later correction creates new versions of affected features and
  cannot erase previously observed outputs. Startup replay repairs a crash
  between the event commit and feature write.
- Invalid schema data is quarantined in the raw JSON journal and quality log.
  HTTP failures and non-JSON response failures record health errors; their
  response bodies are not currently archived. No authentication headers or
  credential-bearing URLs are persisted.
- A feature uses at most twenty preceding contiguous bars. Gaps reset warmup;
  there is no local forward-fill, inferred candle, or future-confirmed pivot.
  Zero-volume candles supplied by a provider remain provider observations.
- The live engine retains 600 bars; append calculation is bounded. A correction
  recalculates only its affected twenty-bar look-forward dependency region.
  It is not a forward-looking trading signal: those later bars already exist
  and revised results are available only at the correction's receipt time.
- The engine has no dependency on client levels. A level created today must
  never appear as historical knowledge before its creation when researched.

## Calculation definitions

| Output | Definition / limitation |
| --- | --- |
| Prior ATR14 | Arithmetic mean of the prior 14 true ranges, requiring 15 prior closes; not Wilder smoothing |
| Range/ATR | Current high-low divided by prior ATR; null for a zero baseline |
| Relative volume | Current venue contracts / mean of previous 20 bars; null for missing or zero baseline |
| Realized vol20 | sqrt(sum of 20 squared log returns)) × 10,000; no annualization |
| Momentum20 | log(current close / close 20 intervals ago) × 10,000 |
| Efficiency20 | Absolute net price move / sum of absolute close changes; zero for a constant series |
| Weighted-price proxy | Volume-weighted `(H+L+C)/3` over 20 bars, explicitly not execution VWAP |
| Directional state | 20-bar efficiency ≥ 0.4 with sign of momentum; otherwise low directional efficiency |
| Expansion flag | Range/prior ATR ≥ 1.5 and body/range ≥ 0.7, with candle direction |
| Prior-range rejection | High exceeds prior-20 high and close is below it, or symmetrical low rejection |
| Book imbalance | `(bid size - ask size)/(bid size + ask size)` over up to top 5 available levels per side |

Thresholds are descriptive design choices, not fitted findings. Current code
uses floating-point prices; raw input values are preserved. Native fixed-point
or decimal event prices should precede sub-tick/execution-cost research.

## What to build next, in order

1. Verify entitled spot data and required display/storage rights; compare the
   client's actual OANDA chart source against Tiingo with synchronized samples.
2. Add continuous session/calendar-aware coverage audits, paginated gap repair,
   source revision sweeps, provider SLA measurements and bounded archival
   partitions. Benchmark restart and write latency; add checkpoints.
3. Evaluate licensed GC futures data. Preserve contract identity, expiries,
   roll rules, basis, native exchange timestamps and sequence semantics.
4. Build point-in-time feature joins, forward outcome labels, purged walk-forward
   folds and simple cost-aware baselines before any signal interface.
5. Formalize one client hypothesis with actual Pine source and known examples.
   Record the exact rules and freeze them before looking at holdout outcomes.
6. Introduce validated models only after incremental value survives controls,
   costs, parameter perturbations and an untouched test period.

Production deployment is a separate stage: authentication, TLS, account/tenant
isolation, backup/restore drills, secrets management, package security updates,
process supervision, capacity limits and licensed distribution review are not
implied by this local demonstration.
# Version 0.8 update: explicit markets and account boundaries

BTCUSD now runs as an independent Delta India perpetual alongside PAXGUSD and
optional Tiingo XAUUSD reference. The registry drives adapter startup and the
market selector. Explicit packet routing, composite OI keys, per-market health,
selected-market books/tape and scoped diagnostic displays prevent market mixing.
The additive schema migration preserves existing event IDs and gold archives.
See [multi-market design](MULTI_MARKET.md) for resource bounds and extension limits.

Client information now identifies XM and a current SharkFunded account; exact
execution server/account symbol are still unknown. The earlier OANDA chart
reference is visual/source context, not evidence of the client's execution feed.
MT5 feed/contract profiles will be separate from funded-firm or personal risk
profiles. No firm-specific risk constants, MT5 account connection or broker
execution have been implemented. BTC paper hypotheses remain disabled pending
market-specific testing. See [client feed roadmap](CLIENT_FEED_ROADMAP.md).

## Version 0.10: two clocks and client-conditioned entry hypotheses

Provisional intrabar measurements use the existing forming display cache and
closed reference bars. They never mutate confirmed features, detections or paper
decisions. SSE supplies live inspector measurements separately from confirmed
multi-horizon context. Selecting historical candles now affects the inspector
only; global measured evidence stays current.

The client entry assistant is separate from autonomous PaperEngine. It consumes
eligible new closed events and checks fresh quotes on a two-second clock,
regardless of whether a browser is open. Thesis revisions, rule versions,
evidence and state transitions append to schema-3 SQLite tables and research
exports. It cannot create a candidate retrospectively from a drawn historical
level. Invalidated theses survive restarts; unfinished evidence is reset on
restart rather than assuming the intervening path. The first rule family is an
unvalidated baseline that can be replaced after empirical comparison.

Recommended deployment separates a hosted authenticated web/research core from
an explicitly identified MT5 collector on Windows. Execution feed/server/symbol,
chart basis/session, and account-risk profiles are separate concerns. The current
MT5 probe exports market observations only and pins the intended terminal/account;
no authenticated network bridge or execution-account integration is implied.
