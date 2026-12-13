# Independent entry assistance, forecasts and portable MT5 — proposed next release

This is a design, not a statement that these capabilities are already implemented.
It incorporates the client's clarified requirement of 5 October 2026.

Approved for implementation. Version 0.14 implements the first two stages as
experimental independent watches and cost-scenario paper tracking. See
[implemented rules and limitations](INDEPENDENT_ENTRY_ENGINE.md). Client-PC
setup and validated model promotion remain later stages; this design is not
a claim that all stages are complete.

## Product boundary

The primary entry assistant must run without drawings or client theses. Its
states are scanning, setup developing, confirmation pending, candidate,
risk/data blocked, invalidated and expired. Continuous assistance means updating
these states and reasons, not continuously emitting trades.

The existing client-thesis assistant remains separate. A supplied level adds
focused monitoring and a client-directed invalidation/target; it cannot silently
change an autonomous plan or raise its claimed probability. Any eventual value
of agreement with client levels must be tested as an additional feature.

The current v0.13 analyst is descriptive, and the entry assistant is thesis
conditioned. Paper plumbing exists, but XM/BTC generation is disabled. Existing
paper outcomes are gross simulated quote outcomes, not broker fills or net profits.

## Shared decision engine

1. Assemble a timestamped evidence snapshot from each source, preserving market,
   units, quote basis, availability, age, gaps and clock uncertainty. Only evidence
   available at decision time is admissible. Missing capabilities remain missing.
2. Describe regimes and horizon conflicts without assuming their predictive value.
3. Detect independent, versioned setup families. Start with a small experimental
   set: range break plus held retest; failed break plus reclaim; directional pullback.
4. Track developing and confirmed evidence separately; freeze setup references.
5. Construct an explicit candidate: direction, entry condition/band, structural
   invalidation, target rationale, holding/entry window and cancellation conditions.
   ATR can inform a declared experimental buffer; no stop is tuned solely to
   produce attractive R:R. No target is called optimal before validation.
6. Gate candidates on same-market quotes, chase distance, spread, price grid,
   known/configured costs, meaningful reward distance and data quality.
7. Publish independent assistance and optionally paper-track qualifying candidates.
   Keep client-level watches in their own module and UI.
8. Save every decision snapshot and subsequent outcome, including rejected,
   cancelled, missing-path and failed hypotheses. No retrospective live signals.

XM is the broker gold price source. Tiingo is a distinct OTC reference; Delta
PAXG supplies separate tokenized-gold venue context. Neither their prices nor
their volumes are averaged/summed. Auxiliary evidence requires an empirically
tested relationship before it controls a broker trade. Cross-feed lead/lag
research additionally requires reliable time alignment. BTC is a separate market.

An optional language model may explain the computed evidence. It must not invent
prices, probabilities, order flow or predictive confidence. Numeric plans and
forecast results come from reproducible rules/models, with recorded versions.

## Forecasts and statistical promotion

The prediction UI should have useful active conditional scenarios alongside an
explicit validation status. A conditional scenario can name existing measurable
boundaries and what would invalidate it before its objective is reached. It
remains an unvalidated hypothesis, not a calibrated forecast.

Define outcomes precisely before fitting: e.g. specified upper barrier reached
before lower barrier within a fixed horizon, or a future return distribution.
Scalp, intraday and swing are separate horizons/experiments. Evaluate net
expectancy, adverse/favorable excursion, costs, missed entries and calibration;
win rate alone is insufficient.

Use chronological walk-forward tests, separation of overlapping outcome windows,
an untouched final test period, simple baselines and prospective paper capture.
Test robustness across sessions/regimes and cost assumptions; account for the
number of variants tried. Publish probabilities only with out-of-sample
calibration/support and uncertainty. A model must abstain outside its validated
domain. More indicators or stored feature revisions do not establish more
independent predictive evidence.

Available XM OHLC history supports exploratory price-based research. The existing
historical evaluator deliberately skips estimated broker-clock data for execution
validation. Improve session/DST verification and collect broker bid/ask tick
history, if genuinely supplied, plus forward quote paths. These are broker
quotes, not centralized trades. Paper outcomes remain uncertain across outages;
fees, financing and slippage need explicit schedules/scenarios.

## Client PC delivery

The current demo collector cannot be shipped unchanged: demo/account/server/symbol,
terminal path and package path are pinned to this machine. Build a local setup
workflow that discovers running MT5 terminals, verifies connection, shows the
server/account locally, lists candidate gold contracts/specifications and saves
the selected feed profile. Multiple terminals/symbols require a one-time choice.

Discovery must not silently switch or log into an account. Passwords remain in
MT5. An investor-login terminal is preferred where available; code that omits
trading calls beside a master-login terminal is not broker-enforced read-only.
No orders, balance or position export is needed for market-data assistance.

After setup, launch Observatory, reconnect to the selected terminal, verify
identity/specifications, catch up history and resume new live observation.
Changed account/server/contract creates an explicit new source/profile rather
than mixing histories. Failed/stale verification suspends candidate generation.
The existing +3h XM clock estimate cannot be copied blindly to another server.

Package a reproducible Windows runtime/dependencies, local launcher, setup UI,
health diagnostics and separate user data/secrets. The PC must stay awake and
MT5 connected for capture. Later move this collector to Windows VPS and add
authenticated encrypted transport to the hosted application; the local web
server is not yet suitable for public exposure.

## Recommended implementation order

1. Shared evidence/decision snapshot and independent setup state machines on
   the verified local XM demo feed; retain the client-thesis module separately.
2. Broker-specific experimental paper plans with full lifecycle, cost assumptions,
   gap handling, provenance and performance diagnostics. No live orders.
3. Portable terminal discovery/setup and feed-profile verification, tested on
   another Windows machine and the selected client broker/server before delivery.
4. Historical/forward validation, then calibrated forecasts only where supported.

Primary references checked 5 October 2026:

- [MT5 terminal initialization](https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py)
- [MT5 quote tick retrieval](https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksfrom_py)
- [MT5 master/investor authorization](https://www.metatrader5.com/en/terminal/help/startworking/authorization)
- [Probability calibration](https://scikit-learn.org/stable/modules/calibration.html)
