# GOLD MARKET INTELLIGENCE & QUANTITATIVE RESEARCH PLATFORM

**Status:** Active Development  
**Primary Market:** Gold  
**Primary Instrument:** XAU/USD  
**Initial Reference Data:** Tiingo / equivalent verified provider  
**Initial Venue-Level Activity:** Delta Exchange India PAXGUSD  
**Future Professional Data:** CME/COMEX Gold Futures (GC) and/or other appropriate institutional data sources  
**Primary User:** Experienced discretionary gold trader  
**Immediate Objective:** Working end-to-end demo  
**Long-Term Objective:** Professional-grade continuous market-intelligence and quantitative research platform

---

# 0. DOCUMENT STATUS — IMPORTANT

This document is a **living project-context document**.

It is NOT a rigid technical specification.

It records:

- project goals
- known requirements
- client context
- current discoveries
- current assumptions
- current hypotheses
- potential architecture
- potential data sources
- initial demo priorities
- long-term research direction

The implementation/architecture agent is explicitly authorized to:

- challenge this document
- modify it
- simplify it
- replace parts of it
- propose a different architecture
- propose different technologies
- propose different data sources
- reject weak assumptions
- add better analytical methods
- remove features that do not provide measurable value

when there is a technically, quantitatively, or empirically stronger alternative.

## The ultimate objective is NOT:

"Build exactly what this document describes."

## The ultimate objective IS:

> Build the strongest practical market-intelligence and quantitative research system possible for the client.

Optimize for:

1. measurable information
2. reliable data
3. sound quantitative methodology
4. robust engineering
5. empirical validation
6. reproducibility
7. explainability
8. extensibility
9. realistic research
10. eventual statistically demonstrated trading edge

Any assumption in this document should be treated as a hypothesis until verified.

The system should be designed to discover what actually works rather than assuming that any trading concept has predictive power.

---

# 1. EXECUTIVE VISION

We are building a continuously operating **Gold Market Intelligence and Quantitative Research Platform**.

The immediate purpose is to help an experienced discretionary gold trader see market information, structure, activity, relationships, and statistical context that is difficult to obtain from a normal TradingView workflow.

The long-term objective is to evolve this into a serious quantitative research system capable of:

- continuously observing the market
- measuring market behavior
- detecting events
- identifying market regimes
- combining multiple information sources
- testing trading hypotheses
- discovering statistically meaningful patterns
- generating research-backed candidate signals
- validating those signals out-of-sample
- eventually supporting live signal generation
- potentially supporting execution in a much later phase

The system must NOT simply become another charting indicator.

The desired evolution is:

```text
RAW MARKET DATA
       ↓
MARKET OBSERVATION
       ↓
FEATURE ENGINEERING
       ↓
MARKET STRUCTURE
       ↓
LIQUIDITY / FLOW / MICROSTRUCTURE
       ↓
EVENT DETECTION
       ↓
MARKET REGIME
       ↓
MULTI-HORIZON ANALYSIS
       ↓
CLIENT METHODOLOGY CONTEXT
       ↓
RESEARCH
       ↓
STATISTICAL VALIDATION
       ↓
SIGNAL DISCOVERY
       ↓
VALIDATED LIVE SIGNALS
2. CORE PHILOSOPHY

The system should answer:

"What is the market doing right now, what measurable evidence supports that interpretation, and what does historical research say about similar situations?"

It should NOT simply answer:

"Should I buy or sell?"

The system should first establish:

Observation

What objectively happened?

Interpretation

What market condition does the evidence resemble?

Prediction

What has historically happened after similar conditions?

Decision Candidate

Only after sufficient evidence and validation:

Is there a statistically defensible setup?

This distinction is fundamental.

3. MOST IMPORTANT ARCHITECTURAL PRINCIPLE
THE MARKET ENGINE MUST OPERATE INDEPENDENTLY OF CLIENT LEVELS.

The system must NOT work like:

Price reaches client level
        ↓
System wakes up
        ↓
Analyze market
        ↓
Tell trader what happened

Instead:

MARKET EVENT
      ↓
UPDATE MARKET STATE
      ↓
UPDATE TIMEFRAME STATES
      ↓
CALCULATE FEATURES
      ↓
UPDATE STRUCTURE
      ↓
UPDATE LIQUIDITY
      ↓
UPDATE FLOW
      ↓
DETECT EVENTS
      ↓
UPDATE REGIME
      ↓
UPDATE SETUP CANDIDATES
      ↓
CHECK CLIENT CONTEXT
      ↓
UPDATE UI

This happens continuously.

Every candle/event should potentially update the system.

Client levels are contextual information.

They are NOT the activation mechanism for market intelligence.

4. CLIENT PROFILE

The primary user is an experienced discretionary gold trader with approximately eight years of market experience.

The trader:

focuses heavily on gold
uses multi-timeframe analysis
manually marks many levels
assigns different meanings to different levels
uses FVG concepts
uses order-block concepts
uses custom structural levels
uses levels derived from specific price legs
evaluates multiple timeframes simultaneously
trades scalp setups
trades intraday setups
trades swing setups
has developed proprietary discretionary rules over years of experience

The system should complement this experience rather than blindly replace it.

The initial role is:

A continuously operating market-intelligence assistant that exposes measurable market information and organizes it into useful context.

Long-term:

A quantitative research system capable of determining which parts of the trader's methodology, market behavior, or combinations of measurable conditions actually possess statistical edge.

5. DO NOT ASSUME THE CLIENT'S METHODOLOGY IS CORRECT

The client's methodology is valuable context.

It is NOT automatically ground truth.

For example, the system must not assume that:

FVGs always work
order blocks always work
liquidity sweeps always work
C1/C2 levels have predictive power
a particular timeframe is superior
a particular pattern implies institutional activity
a particular level will produce a reversal
a discretionary rule has positive expectancy

Instead:

CLIENT HYPOTHESIS
       ↓
FORMALIZE
       ↓
COLLECT DATA
       ↓
LABEL EVENTS
       ↓
BACKTEST
       ↓
OUT-OF-SAMPLE TEST
       ↓
STATISTICAL EVALUATION

The system should be capable of discovering that a concept:

works
does not work
works only in certain regimes
works only on certain timeframes
works only with additional conditions
has no measurable edge

That is a feature, not a failure.

6. CLIENT LEVELS ARE SEMANTIC OBJECTS

The client may have dozens of levels.

Each level may represent a different concept.

Examples:

4H bullish FVG
Daily bearish FVG
1H C1
15M C2
Daily order block
4H order block
previous swing high
previous swing low
liquidity level
custom structural zone
leg-derived level
manually defined proprietary level

Therefore the system must NOT represent everything as:

price = 4215.5

Instead, levels should have semantic structure.

Conceptual model:

Level
├── id
├── type
├── direction
├── timeframe
├── price
├── upper_bound
├── lower_bound
├── creation_time
├── source
├── origin_leg
├── parent_structure
├── priority
├── status
├── age
├── methodology_version
└── metadata
7. CLIENT LEVEL INGESTION

Currently, the trader manually marks levels on a TradingView/OANDA chart.

The application cannot magically know those levels.

Therefore level ingestion should be designed as an independent subsystem.

Initial approach

Manual level creation inside the application.

Example:

Add Level

Type:
FVG

Direction:
Bullish

Timeframe:
4H

Zone:
4212.8 - 4218.2

Priority:
High

Notes:
Client-defined 4H bullish FVG
Future approaches

Potential integrations:

TradingView alerts
TradingView webhooks
structured alert payloads
exported level data
Pine-generated webhook messages
automatic reproduction of client methodology

Potential future payload:

{
  "event": "level_created",
  "level_type": "FVG",
  "direction": "bullish",
  "timeframe": "4H",
  "upper": 4218.2,
  "lower": 4212.8,
  "source": "tradingview"
}

The implementation agent may choose a better approach.

8. CLIENT PINE SCRIPT CONTEXT

The client supplied a custom TradingView indicator:

Ultimate MTF OB & FVG Tool V48 Custom

Pine Script version:

Pine v6

The script is an important clue about the client's methodology.

However:

THIS SCRIPT IS ONLY ONE PART OF THE CLIENT'S METHODOLOGY.

The client uses additional concepts and rules that are not represented by this script.

Therefore:

PINE SCRIPT
    ≠
COMPLETE TRADING SYSTEM

It should be treated as:

CLIENT METHODOLOGY MODULE #1

rather than the foundation of the entire platform.

9. PINE SCRIPT CONCEPTS

The script allows the user to define a price leg using two points:

timeA
timeB

It calculates:

leg_high
leg_low

It then applies custom multi-timeframe state-machine logic.

The script processes timeframes including approximately:

12M
6M
3M
1M / Monthly
1W
1D
4H
3H
2H
1H
45m
30m
15m
10m
5m
3m
2m
1m
Current Chart Timeframe

It detects custom bullish and bearish FVG structures.

It distinguishes FVG relationships relative to the selected leg.

It calculates FVG midpoint.

It derives custom levels including C1 and C2.

Conceptually:

Bullish C1
C1 = (leg_low + FVG_top) / 2
Bearish C1
C1 = (leg_high + FVG_bottom) / 2
Bullish C2
C2 = (c1_extreme + FVG_top) / 2
Bearish C2
C2 = (c1_extreme + FVG_bottom) / 2

The script also draws:

FVG boxes
lines
labels
timeframe annotations
C1
C2
other derived levels
10. HOW TO USE THE PINE SCRIPT

Do NOT blindly translate the Pine Script line-by-line into Python.

Instead:

Pine Script
     ↓
Understand the trading concept
     ↓
Extract semantic rules
     ↓
Formalize rules
     ↓
Implement as modular components
     ↓
Test against known examples
     ↓
Backtest

Potential architecture:

CLIENT METHODOLOGY
│
├── Leg Analysis
├── FVG Detection
├── Order Block Detection
├── C1
├── C2
├── MTF Context
├── Structure Rules
├── Liquidity Rules
├── Entry Rules
└── Additional Proprietary Concepts

The architecture may change if a better approach is discovered.

11. DATA STRATEGY

The initial project requires multiple data perspectives.

A single feed is unlikely to provide everything required for a serious market-intelligence platform.

Potential initial sources:

XAU/USD reference price
+
exchange-level activity
+
future centralized gold market

Current working plan:

Initial/demo
Tiingo or another verified XAU/USD reference provider
Delta Exchange India PAXGUSD
Future professional/research
CME/COMEX GC futures
potentially other institutional-quality sources if justified

The implementation agent MUST verify current API availability, symbols, fields, rate limits, latency, licensing, and data quality before depending on a provider.

12. IMPORTANT MARKET-DATA SEMANTICS

XAU/USD spot is an OTC market.

There is no single centralized global spot-XAU/USD exchange whose volume represents the entire global market.

Therefore the system must distinguish:

XAU/USD Reference Price

from:

Venue-Level Traded Volume

and:

Centralized Futures Volume

Example:

XAU/USD
Source: Tiingo
Type: OTC/reference market data

versus:

PAXGUSD
Source: Delta
Type: Exchange-traded venue
Volume: Delta venue traded volume

versus:

GC
Source: CME
Type: Centralized gold futures
Volume: Centralized futures volume

Never represent Delta venue volume as:

"Global Gold Volume"

Never invent a global spot volume figure.

13. DATA PROVIDER ABSTRACTION

Provider-specific implementation must be isolated.

Conceptual architecture:

MarketDataProvider
│
├── XAUUSDProvider
├── DeltaProvider
├── CMEProvider
└── FutureProviders

The market-intelligence engine should consume normalized internal models rather than provider-specific response formats.

This allows providers to be replaced or added later.

14. NORMALIZED MARKET EVENTS

Potential normalized event types:

Quote
Trade
Candle
OrderBookSnapshot
OrderBookUpdate
MarketLevel
SessionEvent

Example:

MarketEvent
├── timestamp
├── symbol
├── source
├── event_type
├── bid
├── ask
├── mid
├── OHLC
├── volume
├── trade_count
├── order_book
├── trades
├── timeframe
└── metadata

The exact schema should be chosen by the implementation agent.

15. CONTINUOUS MARKET ENGINE

The market engine must continuously operate.

Conceptual pipeline:

MARKET EVENT
      ↓
RAW STATE UPDATE
      ↓
TIMEFRAME STATE UPDATE
      ↓
FEATURE CALCULATION
      ↓
STRUCTURE UPDATE
      ↓
LIQUIDITY UPDATE
      ↓
FLOW UPDATE
      ↓
EVENT DETECTION
      ↓
REGIME UPDATE
      ↓
SETUP UPDATE
      ↓
CLIENT CONTEXT
      ↓
UI / STORAGE

The system must not depend on client levels to start this process.

16. MULTI-TIMEFRAME ENGINE

The system should support multiple simultaneous timeframes.

Potential timeframes:

1m
2m
3m
5m
10m
15m
30m
1H
2H
4H
1D
1W
1M

The actual list should depend on data-provider capabilities.

Each timeframe should maintain state.

Example:

1m state
5m state
15m state
1H state
4H state
Daily state
Weekly state

These can then be combined into multi-timeframe context.

17. THREE ANALYTICAL HORIZONS

The client trades across:

scalp
intraday
swing

The platform should therefore provide separate analytical contexts.

SCALP

Potential focus:

1m
2m
3m
5m
10m
15m

Potential features:

microstructure
short-term liquidity
short-term order flow
displacement
immediate continuation
VWAP
trade activity
short-term volatility
INTRADAY

Potential focus:

5m
15m
30m
1H
4H

Potential features:

session structure
intraday liquidity
MTF alignment
expansion
reversal
continuation
VWAP
volatility
client methodology
SWING

Potential focus:

4H
1D
1W
1M

Potential features:

macro structure
major liquidity
HTF FVG
HTF order blocks
regime
major volatility
long-term displacement
broader market structure
18. SHARED ENGINE, DIFFERENT HORIZON CONFIGURATIONS

Do not build three completely separate engines.

Prefer:

SHARED MARKET INTELLIGENCE
          │
    ┌─────┼─────┐
    ↓     ↓     ↓
  SCALP INTRADAY SWING

Share:

data
normalized events
feature calculations
structure
liquidity
market state

Allow horizon-specific:

timeframes
thresholds
feature weighting
setup definitions
context hierarchy
19. PRICE FEATURES

Potential features:

OHLC
returns
candle range
body size
body/range ratio
upper wick
lower wick
close location
rolling highs
rolling lows
momentum
acceleration
distance from levels
distance from VWAP
20. CANDLE ANATOMY

For each candle:

Range = High - Low

Body = abs(Close - Open)

Upper Wick =
High - max(Open, Close)

Lower Wick =
min(Open, Close) - Low

Body ratio:

Body Ratio = Body / Range

Close location:

(Close - Low) / (High - Low)

These should become reusable primitives throughout the engine.

21. VOLATILITY ENGINE

Potential features:

ATR
realized volatility
rolling range
range percentile
volatility expansion
volatility compression
ATR-normalized movement
volatility regime

Example:

Current Range = 2.1 ATR

This is more informative than simply saying:

Large candle
22. PARTICIPATION ENGINE

Where supported by the data source:

venue volume
relative volume
trade count
trade-size distribution
volume acceleration
volume percentile
order-book activity
bid/ask activity

Example:

Delta Venue Volume = 2.4x rolling average

Always identify the source.

23. STRUCTURE ENGINE

Potential detections:

swing highs
swing lows
higher highs
higher lows
lower highs
lower lows
break of structure
structure shifts
consolidation
expansion
trend persistence

Potential states:

TREND_UP
TREND_DOWN
RANGE
COMPRESSION
EXPANSION
TRANSITION
UNKNOWN

Avoid declaring a regime from one candle.

24. LIQUIDITY ENGINE

Potential liquidity areas:

equal highs
equal lows
previous day high
previous day low
previous session high
previous session low
swing highs
swing lows
clustered highs
clustered lows
range extremes

The system may identify:

Potential Liquidity Area

rather than assuming it represents actual institutional liquidity.

25. LIQUIDITY SWEEP DETECTION

Potential heuristic:

Price exceeds previous high
        ↓
Rejection
        ↓
Close returns below

or:

Price breaks previous low
        ↓
Rejection
        ↓
Close returns above

Combine where appropriate with:

wick size
close location
relative activity
follow-through
structure
order-book behavior

Output:

Potential Liquidity Sweep

NOT:

Institutional Liquidity Sweep Confirmed

unless the data genuinely supports that claim.

26. MOMENTUM / DISPLACEMENT ENGINE

Potential measurements:

body/range
ATR-normalized range
consecutive directional candles
acceleration
deceleration
range expansion
close location
momentum persistence

Example:

Range: 2.1 ATR
Body ratio: 81%
Close location: 94th percentile

Possible interpretation:

Strong bullish displacement candidate
27. VWAP ENGINE

Potential calculations:

session VWAP
anchored VWAP where appropriate
distance from VWAP
deviation
VWAP reclaim
VWAP rejection
VWAP trend

Example:

Price above VWAP
Distance = +1.2σ
28. ORDER BOOK ENGINE

Where supported:

best bid
best ask
spread
bid depth
ask depth
depth imbalance
liquidity concentration
changes in depth
order-book pressure

Do not infer hidden institutional intent from a single order-book snapshot.

Order-book information is dynamic evidence.

29. RECENT TRADES ENGINE

Where available:

timestamp
price
size
side if reliably supplied

Potential features:

trade count
trade-size distribution
large-trade frequency
activity acceleration
buy/sell activity where reliably measurable

Never manufacture trade direction if the provider does not supply enough information.

30. CROSS-MARKET ENGINE

Potential instruments:

XAU/USD
PAXGUSD
GC

Potential relationships:

price divergence
synchronized movement
relative momentum
spread
volume confirmation
timing differences
lead/lag

Do NOT assume one market leads another.

Lead/lag relationships should be measured statistically.

31. SESSION ENGINE

Potential sessions:

Asia
London
New York
London/New York overlap

Potential session features:

session high
session low
session range
opening range
session VWAP
session volatility
previous session levels
32. MARKET REGIME ENGINE

Potential regime classifications:

TRENDING_UP
TRENDING_DOWN
RANGE
COMPRESSION
EXPANSION
HIGH_VOLATILITY
LOW_VOLATILITY
TRANSITION

Potential inputs:

volatility
structure
momentum
range expansion
volume
VWAP
persistence
liquidity behavior

The implementation agent may develop a superior regime methodology.

33. OBSERVATION / INTERPRETATION / PREDICTION

The platform must clearly separate:

OBSERVATION

Example:

Range expanded to 2.1 ATR.
Relative venue volume increased to 2.4x average.
Previous swing high was exceeded.
Close occurred near candle high.
INTERPRETATION

Example:

Strong expansion candidate.
PREDICTION

Only after historical analysis:

Historically, similar configurations produced:
...
DECISION CANDIDATE

Eventually:

Setup:
Bullish Expansion

Status:
Candidate

Historical Evidence:
Validated under defined research methodology
34. MOVE EXPLANATION ENGINE

This is a major user-facing feature.

Example:

STRONG BULLISH EXPANSION CANDIDATE

Range:
2.1 ATR

Body:
81%

Relative Venue Volume:
2.4x average

Close Location:
Near candle high

Structure:
Previous resistance exceeded

Follow-through:
Pending

Interpretation:

Evidence is consistent with supported bullish expansion.
Follow-through is not yet confirmed.

Another:

FAILED EXPANSION CANDIDATE

Previous resistance:
Swept

Activity:
Elevated

Upper rejection:
Large

Close:
Returned below resistance

Follow-through:
Weak

Interpretation:

Evidence is consistent with a failed breakout /
reversal candidate.

The engine should explain evidence rather than invent causality.

35. FOLLOW-THROUGH ENGINE

A breakout or displacement should not automatically be considered successful.

Track subsequent behavior.

Potential states:

PENDING
CONFIRMED
WEAK
FAILED
REVERSED

Potential measurements:

subsequent range
subsequent close
continuation
retest
volume
volatility
structure
VWAP behavior
36. CANDLE INSPECTOR

The trader should be able to select a candle.

Show:

Basic
timestamp
open
high
low
close
Anatomy
range
body
body %
upper wick
lower wick
close location
Volatility
ATR
range / ATR
volatility regime
Participation
relative volume
Delta venue volume
trade count
Market Context
VWAP distance
session
structure
swing context
liquidity context
Events
sweep candidate
displacement
breakout
follow-through
reversal candidate
Cross-Market
PAXGUSD state
GC state if available

Each metric must identify its source when necessary.

37. CLIENT METHODOLOGY CONTEXT

Example:

MARKET STATE

Regime:
Expansion

Structure:
Bullish

Liquidity:
Previous High Swept

Participation:
Elevated

VWAP:
Above

Client context:

4H Bullish FVG
1H C1
15M C2

The system combines these without making client levels the trigger.

38. LEVEL LIFECYCLE

Potential statuses:

ACTIVE
APPROACHING
TOUCHED
TESTED
REJECTED
BROKEN
INVALIDATED
EXPIRED

Example:

Created
   ↓
Active
   ↓
Approached
   ↓
Touched
   ↓
Rejected

or:

Created
   ↓
Active
   ↓
Broken
   ↓
Invalidated
39. LEVEL INTERACTION EVENTS

Potential events:

LEVEL_APPROACHED
LEVEL_TOUCHED
LEVEL_REJECTED
LEVEL_BROKEN
LEVEL_INVALIDATED
LEVEL_EXPIRED

These are contextual events.

They do not activate the entire market engine.

40. EVENT ENGINE

Potential events:

CANDLE_CLOSE
PRICE_EXPANSION
VOLATILITY_EXPANSION
VOLATILITY_COMPRESSION
SWING_HIGH_CREATED
SWING_LOW_CREATED
BOS
STRUCTURE_SHIFT
LIQUIDITY_SWEEP
FVG_CREATED
OB_CREATED
LEVEL_APPROACHED
LEVEL_TOUCHED
LEVEL_REJECTED
LEVEL_BROKEN
VWAP_RECLAIM
VWAP_REJECTION
VOLUME_SPIKE
DISPLACEMENT
FAILED_BREAKOUT
FOLLOW_THROUGH_CONFIRMED
REVERSAL_CANDIDATE

Each event should include:

timestamp
source
timeframe
detector version
relevant measurements
context
41. MARKET STATE

Conceptual state:

MarketState
├── timestamp
├── symbol
├── price
├── trend
├── regime
├── volatility
├── ATR
├── VWAP
├── structure
├── liquidity
├── volume
├── trade_activity
├── orderbook
├── recent_events
├── client_context
├── scalp_state
├── intraday_state
└── swing_state

Exact implementation may differ.

42. CANDIDATE SETUP ENGINE

Example:

BULLISH EXPANSION CANDIDATE

HTF Context            ✓
Bullish Displacement   ✓
Elevated Activity      ✓
Structure Break        ✓
Retest                  —
Follow-through          —

Status: DEVELOPING

Potential states:

NONE
WATCH
DEVELOPING
CANDIDATE
INVALIDATED
CONFIRMED

Exact definitions must be documented.

Do not display probability values without statistical validation.

43. SIGNAL PHILOSOPHY

The long-term goal is a system capable of generating high-quality, statistically supported signals.

But "high probability" must NEVER be assumed.

Instead:

Market Pattern
      ↓
Historical Dataset
      ↓
Event Labeling
      ↓
Forward Outcomes
      ↓
Statistical Analysis
      ↓
Model / Rule
      ↓
Out-of-Sample Validation
      ↓
Robustness Testing
      ↓
Signal

A signal should be considered credible only after evidence supports it.

44. NO FABRICATED PROBABILITIES

Never generate statements such as:

87% chance of going up
92% confidence
Institutional buying detected
Guaranteed breakout

unless such numbers are derived from a documented statistical methodology and appropriate validation.

Even then, clearly define:

population
timeframe
sample size
market regime
feature definition
validation period
transaction assumptions
45. RESEARCH ENGINE

The long-term research pipeline:

HISTORICAL DATA
       ↓
DATA CLEANING
       ↓
FEATURE ENGINEERING
       ↓
EVENT DETECTION
       ↓
EVENT LABELING
       ↓
FORWARD OUTCOME ANALYSIS
       ↓
BASELINES
       ↓
BACKTESTING
       ↓
WALK-FORWARD
       ↓
OUT-OF-SAMPLE
       ↓
ROBUSTNESS
       ↓
REGIME ANALYSIS
       ↓
PAPER TRADING
       ↓
LIVE INFERENCE
46. RESEARCH EVENTS

Potential research events:

Level Touch
Level Break
Liquidity Sweep
Displacement
Structure Break
Retest
Continuation
Failed Breakout
Reversal
Absorption Candidate
VWAP Reclaim
VWAP Rejection
Volatility Expansion
Volatility Compression

Each event should store context.

47. FORWARD OUTCOME ANALYSIS

For every event, potentially measure:

Forward return
Maximum Favorable Excursion
Maximum Adverse Excursion
Time to target
Time to invalidation
Continuation
Reversal
Volatility after event

Potential horizons:

1m
5m
15m
30m
1H
4H
1D

depending on the event and research question.

48. FEATURE VECTOR

Potential research features:

HTF context
MTF structure
FVG context
OB context
Liquidity state
Delta venue volume
Relative volume
Trade activity
Orderbook state
ATR
VWAP
Session
Volatility regime
Displacement
Momentum
Cross-market confirmation
Distance from important levels
Time of day
Market regime

The research engine should be free to discover additional useful features.

49. BASELINES

Before complex ML, establish simple baselines.

Potential baselines:

No-trade
Random
Momentum
Mean-reversion
Simple breakout
Simple trend-following
Client-rule baseline

A complex model should demonstrate value beyond appropriate simple baselines.

50. MACHINE LEARNING

Potential models:

Logistic Regression
Random Forest
XGBoost
LightGBM
regime classifiers
time-series models
neural networks where justified

Do NOT begin with deep learning merely because this is an AI project.

Machine learning should follow:

Reliable Data
↓
Clean Labels
↓
Good Features
↓
Baseline
↓
Validation
↓
ML
51. BACKTESTING

Backtests must consider:

spread
slippage
transaction costs
realistic entry
realistic exit
latency
data availability
lookahead bias
survivorship bias where applicable
session effects
execution assumptions

The goal is realistic performance estimation.

52. WALK-FORWARD VALIDATION

Avoid random train/test splitting for time-series trading research.

Prefer chronological evaluation.

Conceptually:

TRAIN
   ↓
VALIDATE
   ↓
TEST
   ↓
ROLL FORWARD

Exact methodology should be chosen by the quantitative research implementation.

53. OUT-OF-SAMPLE VALIDATION

A final test period must remain unseen during development.

Example:

Historical Research
       ↓
Model Development
       ↓
Model Frozen
       ↓
Out-of-Sample Period
       ↓
Evaluation

Do not tune the final model against the final test set.

54. ROBUSTNESS TESTING

Potential tests:

parameter sensitivity
spread sensitivity
slippage sensitivity
market-regime sensitivity
timeframe sensitivity
sample-period sensitivity
trade-order Monte Carlo
drawdown distribution
feature stability

The objective is to determine whether an observed edge is robust.

55. HUMAN-IN-THE-LOOP RESEARCH

The trader can eventually label system outputs:

Correct
Incorrect
Useful
Not Useful
Missed Setup
False Signal

Potential research loop:

ENGINE
   ↓
CANDIDATE
   ↓
TRADER FEEDBACK
   ↓
OUTCOME
   ↓
RESEARCH DATASET
   ↓
RULE / MODEL IMPROVEMENT

This can become a human-in-the-loop quantitative research system.

56. FEATURE VERSIONING

Features should be versioned.

Example:

feature_set_v1
feature_set_v2
feature_set_v3

Changes must not destroy research reproducibility.

57. METHODOLOGY VERSIONING

Client methodology should be versioned.

Example:

methodology_v1
methodology_v2

This is especially important because the trader's rules may evolve.

58. EVENT VERSIONING

Event detectors should also have versions.

Example:

{
  "event": "liquidity_sweep",
  "detector_version": "v1",
  "timestamp": "..."
}

This makes research reproducible.

59. AUDITABILITY

Every important interpretation should be traceable to measurable evidence.

Example:

Expansion Candidate

Why?

✓ Range > 2 ATR
✓ Body ratio > 80%
✓ Relative activity elevated
✓ Close near high
✓ Structure break detected

The system should make it possible to inspect the underlying data.

Avoid unexplained black-box outputs in early versions.

60. DATA PROVENANCE

Every important metric should know:

source
timestamp
symbol
timeframe
calculation version

Example:

Delta Venue Volume
Source: Delta Exchange
Timeframe: 5m
Calculation: Relative volume v1
Timestamp: ...

This becomes critical for research.

61. CROSS-MARKET DATA PRINCIPLE

Different instruments must not be blindly merged.

The system must preserve:

XAU/USD
PAXGUSD
GC

as distinct markets.

Cross-market relationships should be explicitly modeled.

Potential future architecture:

XAU/USD
   │
   ├── Price
   ├── Structure
   └── Volatility

PAXGUSD
   │
   ├── Price
   ├── Volume
   ├── Trades
   └── Order Book

GC
   │
   ├── Price
   ├── Volume
   ├── Open Interest
   └── Futures Microstructure

Then:

CROSS-MARKET ANALYSIS
62. FRONTEND PRINCIPLE

The frontend should be a market-monitoring workstation.

It should prioritize:

clarity
information density
low latency
evidence
interaction
explainability

It should NOT become a decorative dashboard.

63. MAIN DASHBOARD

Conceptual structure:

┌────────────────────────────────────────────────────┐
│ GOLD MARKET INTELLIGENCE                          │
│ XAU/USD     LIVE                                   │
├────────────────────────────────────────────────────┤
│                                                    │
│                    PRICE CHART                     │
│                                                    │
│     Candles + Events + Structure + Levels          │
│                                                    │
├──────────────────────────┬─────────────────────────┤
│ MARKET STATE             │ MARKET FLOW             │
│                          │                         │
│ Trend                    │ Venue Volume            │
│ Regime                   │ Trades                  │
│ Volatility               │ Order Book              │
│ Structure                │ VWAP                    │
│ Liquidity                │ Cross Market            │
├──────────────────────────┴─────────────────────────┤
│ CURRENT MARKET EXPLANATION                         │
│                                                    │
│ Strong bullish expansion candidate                │
│ Range: 2.1 ATR                                     │
│ Relative activity: 2.4x                           │
│ Structure break: YES                              │
│ Follow-through: PENDING                            │
├────────────────────────────────────────────────────┤
│ SCALP       INTRADAY       SWING                  │
└────────────────────────────────────────────────────┘

Exact UI should be decided by the implementation agent.

64. CHART REQUIREMENTS

Potential capabilities:

candlesticks
timeframe switching
zoom
pan
client levels
FVG zones
OB zones
event markers
sweep markers
structure markers
VWAP
session levels
cross-market information

Avoid excessive visual clutter.

Provide toggles/filters.

65. MARKET STATE PANEL

Example:

MARKET STATE

Trend:
Bullish

Regime:
Expansion

Volatility:
High

Structure:
Bullish BOS

Liquidity:
Previous High Swept

VWAP:
Above

Participation:
Elevated

These are analytical states, not guaranteed predictions.

66. DATA HEALTH

The UI must clearly communicate data quality.

Example:

Tiingo XAU/USD      ● LIVE
Delta PAXGUSD       ● LIVE
Order Book          ● LIVE
Recent Trades       ● LIVE

Display:

last update
latency where available
connection state
stale status
provider errors

If a feed is stale:

WARNING:
Delta feed stale by 8.2 seconds

Never present stale information as live.

67. ERROR HANDLING

Handle:

WebSocket disconnect
API timeout
malformed response
rate limits
missing candles
duplicate events
provider outage
timestamp problems
stale feeds
incomplete order book
reconnects

One provider failure should not necessarily crash the entire application.

Example:

Tiingo:
● LIVE

Delta:
⚠ DISCONNECTED

Market Intelligence:
Running with available data
68. SECURITY

Never hardcode credentials.

Use environment variables.

Example:

TIINGO_API_KEY=
DELTA_API_KEY=
DELTA_API_SECRET=

Never commit:

.env
API keys
tokens
private credentials

If private Delta credentials are ever required:

store securely
start with read-only access
never enable trading permissions unnecessarily
do not implement execution without explicit requirements and safety controls
69. NO LIVE TRADING IN INITIAL DEMO

The initial system must be read-only.

It may:

observe
analyze
explain
detect
research
generate candidate setups

It must NOT:

place orders
modify orders
cancel orders
manage live capital
70. RESEARCH / LIVE SEPARATION

Separate live inference from research.

Conceptually:

LIVE ENGINE
│
├── Market State
├── Events
└── Candidate Setups


RESEARCH ENGINE
│
├── Historical Data
├── Feature Engineering
├── Labels
├── Backtesting
├── Models
└── Evaluation

They may share feature definitions.

71. STORAGE

Potential storage:

Demo
SQLite

or another lightweight local solution.

Research

Potential:

PostgreSQL
TimescaleDB
Parquet
Object storage

depending on scale.

Potential datasets:

candles
quotes
trades
orderbook
features
events
levels
research labels
outcomes
models
signals

Do not over-engineer storage before the data pipeline is proven.

72. ARCHITECTURE

A conceptual architecture is:

                    DATA SOURCES
                         │
       ┌─────────────────┼─────────────────┐
       ↓                 ↓                 ↓
    XAU/USD            PAXGUSD             GC
    Reference          Venue Flow        Futures
       │                 │                 │
       └─────────────────┼─────────────────┘
                         ↓
                 PROVIDER ADAPTERS
                         ↓
                NORMALIZED EVENTS
                         ↓
                MARKET DATA PIPELINE
                         ↓
        ┌────────────────┼────────────────┐
        ↓                ↓                ↓
     CANDLES          TRADES          ORDERBOOK
        │                │                │
        └────────────────┼────────────────┘
                         ↓
                  FEATURE ENGINE
                         ↓
       ┌─────────────────┼─────────────────┐
       ↓                 ↓                 ↓
     PRICE           STRUCTURE         LIQUIDITY
       │                 │                 │
       └─────────────────┼─────────────────┘
                         ↓
                  MARKET STATE
                         ↓
             ┌───────────┼───────────┐
             ↓           ↓           ↓
           SCALP      INTRADAY      SWING
             │           │           │
             └───────────┼───────────┘
                         ↓
                  EVENT ENGINE
                         ↓
              CLIENT CONTEXT LAYER
                         ↓
                   SETUP ENGINE
                         ↓
                   DASHBOARD
                         ↓
                  RESEARCH ENGINE

This is a starting hypothesis.

The implementation agent may replace it if it identifies a better design.

73. POTENTIAL SOFTWARE STRUCTURE

A possible structure:

app/
│
├── data/
│   ├── providers/
│   ├── adapters/
│   ├── websocket/
│   └── normalization/
│
├── market/
│   ├── candles/
│   ├── features/
│   ├── volatility/
│   ├── structure/
│   ├── liquidity/
│   ├── momentum/
│   ├── vwap/
│   ├── sessions/
│   └── regimes/
│
├── flow/
│   ├── trades/
│   ├── volume/
│   └── orderbook/
│
├── methodology/
│   ├── levels/
│   ├── fvg/
│   ├── order_blocks/
│   ├── c1_c2/
│   ├── legs/
│   └── client_rules/
│
├── signals/
│   ├── scalp/
│   ├── intraday/
│   ├── swing/
│   └── setup_engine/
│
├── events/
│
├── research/
│
├── storage/
│
├── api/
│
└── frontend/

This is NOT mandatory.

The implementation agent should inspect the repository first and choose the most appropriate structure.

74. TECHNOLOGY SELECTION

Do not blindly impose a technology stack.

Inspect the existing repository first.

Potential technologies include:

Backend
Python
FastAPI
asyncio
WebSockets
Data
NumPy
Pandas
Polars
Storage
SQLite
PostgreSQL
TimescaleDB
Parquet
Frontend
React
Next.js
TradingView Lightweight Charts

These are possibilities, not requirements.

The implementation agent should select based on:

repository
performance
developer productivity
maintainability
real-time requirements
research requirements
deployment requirements
75. PERFORMANCE

The live engine should prefer incremental computation.

Avoid recalculating the entire historical dataset for every market update.

Conceptually:

NEW EVENT
    ↓
UPDATE STATE
    ↓
UPDATE ROLLING FEATURES
    ↓
UPDATE STRUCTURE
    ↓
UPDATE EVENTS

The exact architecture should be optimized based on actual data volume.

76. FIRST WORKING VERTICAL SLICE

The first objective is not to build everything.

Build an end-to-end working path:

LIVE DATA
   ↓
NORMALIZATION
   ↓
CANDLE STATE
   ↓
FEATURES
   ↓
MARKET STATE
   ↓
CHART
   ↓
EXPLANATION

Then expand:

DELTA
   ↓
VENUE VOLUME
   ↓
TRADES
   ↓
ORDERBOOK

Then:

CLIENT LEVELS
   ↓
CLIENT CONTEXT

Then:

SCALP / INTRADAY / SWING

Then:

RESEARCH
77. INITIAL DEMO DEFINITION OF DONE

The demo should ideally provide:

Data
live XAU/USD reference data
live Delta PAXGUSD data
venue-level volume
recent trades
order book where available
Chart
XAU/USD candlestick chart
timeframe switching
basic level support
event markers
Market Intelligence
candle anatomy
ATR
relative activity
displacement
liquidity sweep heuristic
structure
VWAP where feasible
follow-through
Intelligence UI
market state
move explanation
candidate setup checklist
scalp context
intraday context
swing context where feasible
Reliability
feed health
timestamps
stale-feed detection
connection status
78. NOT REQUIRED FOR INITIAL DEMO

Do not waste initial development time on:

automated execution
live trading
deep learning
advanced ML
CME integration if it blocks the demo
full automatic TradingView synchronization
complete reproduction of every client rule
production cloud deployment
portfolio optimization
institutional execution algorithms

These are later phases.

79. WHAT THE DEMO MUST FEEL LIKE

The client should be able to open the application and continuously see:

CURRENT MARKET
      ↓
CURRENT CANDLE
      ↓
CURRENT MARKET STATE
      ↓
CURRENT STRUCTURE
      ↓
CURRENT LIQUIDITY
      ↓
CURRENT PARTICIPATION
      ↓
CURRENT VOLATILITY
      ↓
CURRENT VWAP
      ↓
RECENT EVENTS
      ↓
MOVE EXPLANATION
      ↓
SCALP / INTRADAY / SWING CONTEXT
      ↓
CLIENT METHODOLOGY CONTEXT

The system should feel like:

A continuously observing market analyst sitting beside the trader.

Not:

A TradingView indicator that wakes up when price touches a level.

80. QUANTITATIVE END STATE

The ultimate goal is a serious quantitative research system.

Potential final architecture:

                    MARKET DATA
                         ↓
                  DATA ENGINEERING
                         ↓
                  FEATURE ENGINE
                         ↓
                MARKET INTELLIGENCE
                         ↓
                 EVENT DETECTION
                         ↓
                REGIME CLASSIFICATION
                         ↓
             CLIENT METHODOLOGY CONTEXT
                         ↓
                  RESEARCH DATASET
                         ↓
                 SIGNAL DISCOVERY
                         ↓
                  BASELINE MODELS
                         ↓
                  ML / STATISTICS
                         ↓
                WALK-FORWARD TEST
                         ↓
              OUT-OF-SAMPLE TESTING
                         ↓
                ROBUSTNESS ANALYSIS
                         ↓
                   PAPER TRADING
                         ↓
                LIVE SIGNAL ENGINE
                         ↓
              OPTIONAL EXECUTION
81. WHAT "INSTITUTIONAL-LEVEL" MEANS HERE

Do not interpret "institutional-level" as simply:

more indicators
more AI
more charts
complicated neural networks
huge dashboards
impressive terminology

A serious quantitative system requires:

reliable data
accurate timestamps
reproducibility
data provenance
realistic transaction assumptions
strong research methodology
proper statistical validation
prevention of lookahead bias
walk-forward testing
out-of-sample testing
robustness testing
model versioning
risk management
monitoring
fault tolerance
explainability

Engineering quality and research quality matter more than visual complexity.

82. HIGH-PROBABILITY SIGNAL PHILOSOPHY

The project eventually aims to generate high-quality signals.

However:

HIGH PROBABILITY

must be an empirical result, not a design assumption.

The system should search for configurations where historical evidence demonstrates:

favorable outcome distribution
acceptable adverse excursion
stable behavior
robustness across periods
robustness across regimes
realistic performance after costs
out-of-sample persistence

If no statistically defensible edge exists, the system should say so.

83. SIGNAL OBJECT

A future validated signal could contain:

Signal
├── symbol
├── timestamp
├── direction
├── horizon
├── setup_type
├── market_regime
├── evidence
├── client_context
├── entry_logic
├── invalidation
├── risk_model
├── historical_statistics
├── model_version
├── feature_version
└── confidence_methodology

The exact schema should be determined during implementation.

84. MODEL DEVELOPMENT PRINCIPLE

Prefer:

Simple + Validated

over:

Complex + Unvalidated

A logistic regression with a genuine out-of-sample edge is more valuable than a neural network with impressive backtest numbers caused by leakage.

85. RESEARCH QUESTIONS

The platform should eventually be able to investigate questions such as:

Does a liquidity sweep followed by displacement have
predictive value?

Does elevated venue activity improve breakout confirmation?

Does GC volume improve XAU/USD signal quality?

Does order-book imbalance provide incremental information?

Does the client's FVG methodology produce positive expectancy?

Does C1/C2 context improve entries?

Which regimes favor the client's setups?

Which setups fail most often?

Does a particular MTF sequence have predictive value?

Which features add information beyond price alone?

These are research questions.

They should be tested, not assumed.

86. CLIENT METHODOLOGY RESEARCH

The client's discretionary rules should eventually become formal research hypotheses.

Example:

Client Rule
    ↓
Formal Definition
    ↓
Historical Event Detector
    ↓
Dataset
    ↓
Forward Outcomes
    ↓
Statistical Test

This could transform years of discretionary experience into measurable research data.

87. TRADER FEEDBACK

The trader's feedback should eventually become another information source.

Potential feedback:

Setup Valid
Setup Invalid
Strong
Weak
Missed
False Positive
Useful
Not Useful

This should not automatically become model training data without validation.

Human labels should also be studied for consistency.

88. MODEL / RESEARCH GOVERNANCE

Every production research model should have:

model_version
training_period
validation_period
test_period
feature_set_version
methodology_version
data_sources
parameters
performance_metrics
limitations

This enables reproducibility.

89. MONITORING

Eventually monitor:

data quality
feed latency
missing data
feature drift
regime changes
model drift
signal frequency
signal performance
live vs backtest divergence

The system should be able to detect when its assumptions stop holding.

90. RESEARCH VS STORYTELLING

The system should never optimize for generating impressive explanations.

It should optimize for:

MEASUREMENT
   ↓
EVIDENCE
   ↓
RESEARCH
   ↓
VALIDATION

If the data does not support a conclusion, say:

Insufficient evidence.

That is preferable to inventing a narrative.

91. WHAT THE SYSTEM SHOULD NEVER DO

Never:

fabricate market data
fabricate volume
fabricate trade direction
fabricate order flow
fabricate institutional intent
fabricate probabilities
claim global spot volume from one venue
treat Delta volume as global gold volume
hide stale data
silently substitute missing data
assume every breakout is genuine
assume every sweep is institutional
assume every FVG works
assume every order block works
claim causality from correlation
use future information in backtests
hardcode credentials
execute trades in the initial demo
optimize solely for backtest performance
blindly follow this document when a better approach exists
92. DEVELOPMENT PRIORITIES

When time is limited:

Priority 1

Reliable market data.

Priority 2

Correct normalized architecture.

Priority 3

Continuous market-state engine.

Priority 4

Chart + candle inspector.

Priority 5

Market explanation.

Priority 6

Delta venue activity / order book.

Priority 7

Client levels and methodology context.

Priority 8

Scalp / intraday / swing context.

Priority 9

Historical storage.

Priority 10

Quantitative research.

Priority 11

Validated signal generation.

93. CODING AGENT OPERATING INSTRUCTIONS

When an advanced coding/reasoning agent starts the project:

STEP 1 — INSPECT

Read this document completely.

Inspect the entire repository.

Understand:

current code
existing architecture
dependencies
existing APIs
existing UI
existing database
existing functionality

Do not blindly overwrite existing work.

STEP 2 — VERIFY

Verify external assumptions.

Especially:

current provider APIs
current symbols
current endpoints
WebSocket availability
data fields
rate limits
historical data availability
licensing considerations
timestamps
market-data semantics

Do not assume that an API described in this document still exists exactly as described.

STEP 3 — CHALLENGE

Identify:

architectural weaknesses
incorrect assumptions
missing data
unnecessary complexity
better data sources
better analytical methods
better technology choices

You are explicitly allowed to disagree with this document.

STEP 4 — PLAN

Before writing substantial code:

identify what already works
identify the highest-value vertical slice
identify dependencies
identify risks
select architecture
select technologies
define implementation sequence

Do not ask the user about decisions that can reasonably be made yourself.

Ask only when a decision genuinely requires unavailable information or explicit authorization.

STEP 5 — IMPLEMENT

Build the first complete vertical slice.

Prefer:

Working end-to-end system

over:

Dozens of half-built modules
STEP 6 — TEST

Run:

unit tests
integration tests
provider tests
data normalization tests
feature tests
basic UI validation
live connection tests where appropriate
STEP 7 — VERIFY

Actually run the application.

Confirm that the complete path works:

DATA
 ↓
NORMALIZATION
 ↓
FEATURES
 ↓
MARKET STATE
 ↓
UI
STEP 8 — DOCUMENT

Update:

README
architecture documentation
setup instructions
environment variables
provider information
known limitations
demo instructions
94. CODING AGENT FREEDOM

The coding/reasoning agent should NOT interpret this document as:

"The user has already decided every architectural detail."

Instead:

"The user has provided the problem, objectives, known constraints, useful context, and a starting hypothesis. I should determine the strongest implementation."

The agent is explicitly encouraged to discover:

better architecture
better event model
better feature architecture
better data strategy
better storage strategy
better quantitative methodology
better research methodology
better technology choices

If a proposed design is inferior, replace it.

Explain major deviations briefly.

95. DO NOT OVER-ENGINEER THE DEMO

The demo is a proof of the core concept.

It should demonstrate that the platform can:

OBSERVE
    ↓
MEASURE
    ↓
INTERPRET
    ↓
DISPLAY

The research platform comes later.

Do not spend days building production infrastructure before proving that the market-intelligence engine provides useful information.

96. DO NOT UNDER-ARCHITECT THE SYSTEM

At the same time, avoid building a throwaway script.

The first implementation should have enough separation to evolve into:

LIVE MARKET INTELLIGENCE
        ↓
RESEARCH ENGINE
        ↓
SIGNAL ENGINE

The demo can be small.

The architecture should remain extensible.

97. FINAL PRODUCT VISION

The final system should become something substantially more capable than a TradingView replacement.

Conceptually:

                  GOLD MARKET INTELLIGENCE
                           │
          ┌────────────────┼────────────────┐
          ↓                ↓                ↓
       MARKET DATA      STRUCTURE          FLOW
          │                │                │
          └────────────────┼────────────────┘
                           ↓
                    MARKET REGIME
                           │
             ┌─────────────┼─────────────┐
             ↓             ↓             ↓
           SCALP        INTRADAY        SWING
             │             │             │
             └─────────────┼─────────────┘
                           ↓
                  CLIENT METHODOLOGY
                           │
                           ↓
                     EVENT ENGINE
                           │
                           ↓
                    RESEARCH ENGINE
                           │
                           ↓
                   SIGNAL DISCOVERY
                           │
                           ↓
                  STATISTICAL VALIDATION
                           │
                           ↓
                    LIVE SIGNAL ENGINE
98. THE ULTIMATE QUESTION

The final system should eventually be able to answer questions such as:

What is happening in gold right now?

What measurable evidence supports that interpretation?

Is this expansion, compression, continuation, exhaustion, sweep, or reversal behavior?

What is happening across scalp, intraday, and swing horizons?

How is XAU/USD behaving relative to other available gold markets?

What is venue-level participation doing?

What is the order book doing?

What liquidity event just occurred?

How does the current market state relate to the client's methodology?

What happened historically when similar conditions occurred?

What was the forward outcome distribution?

Does the current configuration have statistically demonstrated predictive value?

Does that edge survive out-of-sample testing?

Does it survive realistic costs and slippage?

Does it work across different market regimes?

Is the edge robust enough to become a live signal?

That is the real destination.

99. NORTH-STAR PRINCIPLE

Do not build an AI that tells the trader what he wants to hear.

Build an empirical market-observation and research machine that can tell the trader:

WHAT HAPPENED
      ↓
WHAT IS HAPPENING
      ↓
WHAT EVIDENCE SUPPORTS IT
      ↓
WHAT THE MARKET STATE RESEMBLES
      ↓
WHAT THE CLIENT METHODOLOGY SAYS
      ↓
WHAT HAS HISTORICALLY HAPPENED
      ↓
WHETHER A STATISTICAL EDGE EXISTS

The system should be comfortable saying:

No edge detected.

when the evidence does not support one.

That is more valuable than a confident but unsupported signal.

100. FINAL SUCCESS CRITERIA

The project is successful if it evolves from:

A trader looking at a chart

into:

A trader + continuous market intelligence

and eventually into:

A trader + quantitative research system

The ultimate objective is a platform capable of exposing market information that the trader cannot easily see through his existing workflow and, after rigorous empirical research, discovering statistically defensible trading opportunities.

The system should be:

CONTINUOUS
MODULAR
DATA-DRIVEN
MULTI-TIMEFRAME
MULTI-MARKET
MULTI-HORIZON
AUDITABLE
EXPLAINABLE
RESEARCHABLE
QUANT-READY
PROVIDER-AGNOSTIC
CLIENT-AWARE
EMPIRICALLY VALIDATED

Most importantly:

The architecture must remain open to discovering that our current assumptions are wrong.

The objective is not to prove our original ideas.

The objective is to discover what actually works.


### One thing I deliberately changed

I **didn't lock Astra into the Tiingo + Delta + exact architecture + exact feature list**. Those are now treated as the **current starting hypotheses**.

That gives Astra room to say, for example:

> "After inspecting the repository and verifying the available data, I think a different architecture/data source is materially better."

That's exactly what we want from the highest-reasoning model.

And the most important line in the entire document is essentially:

> **Build the best system, not the system described in this document.**

That gives you the best balance between **giving Astra enough context to understand the project immediately** and **not constraining it with our current, possibly imperfect assumptions**.

## Verified implementation checkpoint · 2 November 2026

- `paper-decision-v3` is deployed. Official Fed/BEA/BLS RSS metadata is wired
  into per-account entry/watch/Telegram qualification, with post-news data and
  spread checks. Known published-release protection defaults on in Normal mode
  without manual calendar setup. Reviewed scheduled coverage remains a separate
  requirement where enabled. Corrected compatible request headers and the BLS
  calendar's source-specific US-Eastern alias restored BLS access: all three RSS
  providers and both BLS/FOMC scheduled sources are current. Broader market news
  coverage remains partial. No sentiment/consensus surprise or directional news
  advantage is claimed. See `docs/NEWS_ENGINE_INTEGRATION_20261102.md`.
- Deployment proof: `artifacts/news-integration-20261102/deployment-check.json`.
  The application is ready, capture healthy, fixed reference-strategy protocol
  still matches, and real-browser desktop/mobile proof is retained. Combined
  affected news/decision/runtime/replay/calendar/input suite: **149 passed**.
- The bounded calibration trial ended with **192 endpoint evaluations**, 96
  origins over one UTC day. Results are mixed and do not establish improvement.
  It is not promoted. Its standalone recovery archive is
  `backups/calibration-shadow-20261101/evidence-bounded-trial.zip`, verified
  without the live journal. Live orders remain disabled.
- The reference paper journal still has only four admitted paths (three
  resolved, one interrupted/unknown), and zero qualifying post-registration
  cohorts. Tiny positive paper averages do not establish a profitable strategy.
- Offline compact replay preserves exact trades/skips and omits large chart
  timelines/write-only scratch history. Measured on 1,800 PAXG 5m candles:
  peak process working set fell from 106,061,824 to 73,072,640 bytes, with equal
  trade and skip checksums. The chart replay keeps its default detailed mode.
- `scripts/study_extended_entries.py` completed sequential development on
  **305,449 frozen native candles**, BTC/PAXG × 1m/5m/15m/1h/4h/1d. Inputs,
  costs and four existing policies are frozen in
  `artifacts/extended-entries-20261102`. This is already exposed history,
  not a fresh holdout. Do not tune/promote from the best aggregate result.
  Full results retain split failures, cost stress, unknown paths and gaps.
  Baselines resolved 977 modeled paths, with 11 of 12 cohorts negative after
  declared costs. BTC 4h's positive baseline has only 12 trades. PAXG 15m's
  higher-frame/cost variant is a research lead (+0.186R over 54 trades), with
  only 14 and 9 trades in its later splits; it is not validated or promoted.
- Always-on hosting, a full off-machine restore, actual broker fills/funding,
  broker-verified account state, robust profitable entries and dependable
  next-candle/full-path accuracy remain unachieved. No new source backup should
  be described as a full market-journal recovery.

## Independent PAXG 15m candidate · implementation

- `paper_candidate.py` / `paper_candidate_service.py` implement a separate
  cost-aware PAXG 15m paper portfolio, using frozen 1h context and the existing
  structural setup rules. It reads native candles and archived checked-book
  quote projections from the market journal without writing to that journal.
- The create-only protocol is `artifacts/paxg15m-candidate-v1/protocol.json`;
  the separate ledger is `data/paper-candidate/paxg15m-v1.sqlite3`. Registration
  occurs after deployment against fresh checked runtime telemetry. Preserve
  existing protocols/evidence; changed code pauses the candidate.
- First 100 admissions or maximum 365-day entry window, then final outcomes.
  Research criteria: 95 resolved, 60 entry days, 95% path/runtime-source coverage,
  maximum 10R realized paper drawdown, positive adjusted day-clustered net bound
  and doubled-cost sensitivity. These are review criteria, not a time promise
  or automatic permission to trade. Existing reference-strategy registration
  and normal signals/alerts remain separate and unchanged.
- Recorded inputs can reproduce every trade/update in a fresh in-memory store,
  without opening the production market journal. News context freezes with each
  observation. Exports prepare future trade-quality training examples while
  keeping interrupted/time-exit barrier labels censored. Probabilities and
  expected returns remain unset; no trained model or profitable edge is claimed.
- `/paper-candidate` is a read-only auto-refreshing original-style dashboard,
  linked from Signal results. Desktop/390px browser proof passed with no page
  overflow or browser exceptions. Latest focused candidate/access/runtime/
  signal/news/replay suite: 143 passed. See `docs/PAXG15M_PAPER_CANDIDATE.md`.
- Deployment checks found the live public product dictionary has no
  `available_us`. The candidate publisher now records a stable conservative
  first-observation time without altering the runtime product. Registration
  requires matching loaded worker code identity, a checked clock and fresh
  checked-book source. The final focused suite after these fixes passed 84 tests
  (overlapping the earlier 143). No candidate protocol was created before this
  metadata correction; there are no earlier candidate trades to relabel.
- Candidate is now registered and collecting. Protocol checksum:
  `00ba9a9d86dfebe0ccb56ad3856cf4f17edf0e8ac4a679bd0ec92c2cc574bd24`.
  Deployment proof: `artifacts/paxg15m-candidate-v1/deployment-check.json`.
  Actual initial replay: 81 recorded warm-up/session inputs, zero trade updates
  and zero admitted candidate trades. This verifies setup/context recovery, not
  trading accuracy. A fresh SQLite snapshot plus protocol restored/replayed at
  `backups/paxg15m-candidate-20261102-initial` (about 301 KiB), without opening the
  production journal. Source snapshot: `backups/observatory-20261101T212236717657Z`.
  Existing reference-strategy protocol remains matched and the private candidate
  API requires sign-in. The candidate page is `/paper-candidate`.
  Do not edit frozen candidate producer files while claiming this same protocol
  remains active. No fitted trade-quality model, validated profitability,
  improved forecast accuracy or live execution is claimed.

## Broader historical strategy research · 2 November 2026

- User requested faster historical testing, multiple independent strategy
  families and an adaptive quant approach instead of only waiting for the
  independent PAXG candidate. Added offline-only `strategy_lab.py`, with six
  hypotheses × two lookbacks × two holding periods, plus static, rolling and
  regime-dependent selectors. No production producer modules were edited.
- `artifacts/strategy-lab-20261102` freezes 24 experts + three selectors across
  BTC/PAXG × six native frames, using the existing 305,449 verified frozen bars.
  Three complete cost/execution scenarios and eight causal chronological folds
  produced 972 related portfolio evaluations in 231.4 seconds. All paths and
  selector choices reproduced exactly: 101,942 related records, not independent
  observations. Full report checksum:
  `c2fcdfc4c957c3bf95ee345eddc1047b20848e3c1e47d7e5e7f7c465001dc043`.
- Training purges crossing outcomes and has a boundary embargo. Features use
  completed bars, resets at gaps; next-open fills are adverse and tick-rounded.
  Double costs and extra-bar/adverse-funding scenarios rerun whole portfolios.
  Both-barrier/gap/boundary paths remain unknown, with an explicitly assumed
  -1R sensitivity, not a guaranteed worst-case bound. Weekly approximate bounds
  account for 324 native model/cohort trials; repeated prior exposure still makes
  this exploratory. **Zero passed the predeclared robustness screen.**
- Newly acquired earlier-period Binance public spot history challenged two
  fixed recent leads plus four comparators: PAXG 4h 2021–2025 and BTC daily
  2018–2025, 13,872 complete candles. Six shortened provider intervals were
  preserved and excluded as gaps. First acquisition failed validation before
  analysis; keep `artifacts/strategy-transfer-20261102` and its raw response.
  Corrected v2 protocol changes import handling only, not strategy parameters.
- `artifacts/strategy-transfer-20261102-v2`: PAXG's recent 4h breakout lead
  +0.492R/31 admissions became -0.033R over 312 earlier spot-price paths;
  2021–2024 each lost, 2025 gained. BTC daily expansion +0.054R/108 paths has
  a negative adjusted lower bound. No universal/profitable edge is established.
  USD/USDT, spot/perpetual basis, historical funding/fees and borrowing/fills
  differ: this is isolated transfer research, not Delta execution validation.
  No derived model/signal from that source is exported to the client engine.
- Transfer raw inputs and all 18 portfolios replayed without network or the live
  journal. Report checksum:
  `418b160fb003837b4afb3a43f4f56052a21ed048e1e3a83cc7e5449bccb25abf`.
- Readable findings: `docs/STRATEGY_LAB_20261102.md`. New engine/importer checks
  passed 13 tests; larger affected suite is recorded in the research health proof.
  Existing independently registered PAXG 15m candidate/reference protocols stay
  matched. The app stayed PID31872, ready, capture healthy, queue zero, fresh
  checked quotes; public login HTTP200. No restart or live execution.

## Learned conditional net-trade model · 2 November 2026

- User authorized implementation of multiple models for reliable/profitable
  entry signals. Audited the existing reference XGBoost and sampled-flow
  studies first: neither established a tradable directional advantage; pooled
  receipt-causal flow history was too small for its earlier test contract.
- Added offline `trade_quality.py` / `trade_quality_study.py`. The target is
  modeled net trade return plus probability of positive net return, not candle
  colour. Actions are considered at every completed bar, independently of old
  indicator/pattern setup admission. Fixed 1.5 prior ATR stop, 2R target, 12-bar
  maximum holding; declared costs/spread/slippage and unknown paths retained.
- Three fixed model/control views: price XGBoost regression/classification,
  economic XGBoost with mark/index basis, funding-rate/OI/peer context, and a
  50/50 economic XGBoost + regularized linear blend. No hyperparameter grid or
  test-dependent promotion. Forty-four numeric features; rates are not treated
  as realized funding payments, and no inverse BTC/gold correlation is assumed.
- `scripts/download_trade_quality_inputs.py` froze aligned BTC/PAXG native
  5m/15m/1h over March–October, reusing prior inputs and acquiring missing public
  Delta history plus hourly references. Seventy saved public requests, two
  missing BTC OI hours left missing. Source manifest:
  `artifacts/trade-quality-inputs-20261102/manifest.json`, checksum
  `8056191fac5e24d330ebbe0f2f5ad1137721be8738b5bfc1734629ee3eebce69`.
  Initial download disconnected; resume tuple/list implementation repair was
  explicitly recorded, original acquisition plan preserved before any fitting.
- Four monthly evaluations (July–October): 90 earlier fitting days, 15 separate
  calibration days, 15 further qualification days, crossing labels purged.
  396,392 related action records, 127,263 resolved modeled labels; these are not
  independent samples/trades. Fit rows per fold: 12,739/11,973/11,509/11,317.
- Result: **no model/cohort passed earlier qualification; zero qualified test
  trades**. Ungated PAXG 15m proposals: price control 82, mean -0.071R;
  economic XGBoost 24, -0.361R; blend four, -0.306R. Isolated one-trade gains
  elsewhere are not evidence. No reliable/profitable entry improvement achieved.
- Research protocol `artifacts/learned-trade-quality-20261102/protocol.json`
  checksum `65a523b174cc63b852afded5cc0e7d11f35db07021705af021a2f72eb3e7135e`.
  Report checksum
  `a165b8d6e3339d099b7d869aa8d7cc2f65246da12a0b1d25c3c8b1ffee67f390`.
  Preserve code hashes/protocol and failure evidence. Do not silently tune and
  relabel these periods as untouched. Models are not deployed to client signals.
- Saved native model JSON and numeric linear coefficients restored; 494,352
  related prediction/action pairs, 192 monthly portfolio views and all 112
  diagnostic paths reproduced without network/live journal. Proof:
  `artifacts/learned-trade-quality-20261102/replay-proof.json`.
- Main fitting/preparation took 262.9 seconds. Optional isolated research env,
  one CPU thread, below-normal priority and bounded memory. Input set ~7.5MiB,
  model/dataset evidence ~32.2MiB. No new always-on training or live app imports.
- Details: `docs/LEARNED_TRADE_QUALITY_20261102.md`. Actual historical receipts,
  funding settlements, broker fills and broad profitable signals remain gaps.
  Current news protection and registered PAXG/reference paper protocols remain
  unchanged. No live strategy, account settings, Telegram messages or broker
  execution were modified.

## Persistent portfolio / funding challenge and external source review · 2 November 2026

- Added offline `persistent_portfolio.py`, native/earlier/long study runners and
  independent replay tools. Holds buffered volatility-sized BTC/PAXG hourly
  exposure; turnover costs, rounded quantities, cash/lot reconciliation and
  explicit debit-only funding sensitivities. No assumed funding income or
  verified executable cash-and-carry return. Current 4h/8h funding intervals are
  not historical settlement proof. The local 10% cooldown is not a lifetime
  account-loss cap; do not represent it as prop-firm compliance.
- Frozen original daily-trend primary lost 1.15% over July–October. Adaptive
  research lead gained 2.57% (stress +0.51%); earlier native March–June +4.37%,
  combined diagnostic +7.12%. Adjusted lower mean evidence remained insufficient.
  Preserve this as retrospective lead selection, not an original-primary win.
- Unchanged adaptive lead FAILED 2021–2025 BTC/PAXG spot-price transfer: -25.92%,
  stress -30.93%, even no-funding diagnostic -7.38%. Close drawdown 30.91%.
  Spot/perpetual/USDT/funding/fill differences and 19 missing joint-grid hours
  prohibit executable reliability claims. No source-derived signal was exported.
- Native 60 scenarios / 8,458 related order events independently reproduced;
  long 87,610 candles rebuilt, 10 shortened intervals quarantined, 12 scenarios /
  13,662 related orders reproduced. Both proofs use no network/live database.
  Reports/protocols preserved in `artifacts/persistent-portfolio-20261102`,
  `artifacts/persistent-portfolio-earlier-20261102`, and
  `artifacts/persistent-long-history-20261102`. Details and checksums:
  `docs/PERSISTENT_PORTFOLIO_20261102.md`. Twenty-seven affected tests passed.
- Latest user steering requested review of Jakeschincariol/trader-skill. Reviewed
  public commit `5189e79b9a480755a3733ac9713f5353981dbe18`, descriptions, key
  helpers and tests without installing/running it. Useful position-aware news,
  batch risk and exact-order approval patterns; principally US stocks/ETFs,
  crypto rejected by its risk helper. No validated next-candle/path model or
  after-cost strategy performance found. Recommend adapting explanatory brief
  ideas within Candlex's existing shared decision path, not a second risk engine.
  Full scoped review: `docs/TRADER_SKILL_REVIEW_20261102.md`.
- No production producer, accounts, Telegram or brokerage execution changed.
  Reliable/profitable forecasts or entry signals remain unestablished; preserve
  failures and the registered candidate/reference protocols.

## Signal-only execution review release · 2 November 2026

- User requested using the useful trader-skill ideas and focusing exclusively on
  reliable/profitable trade signals. Adapted workflow patterns natively; no
  third-party package installation, brokerage connection or failed-model promotion.
- Added `signal_execution.py`: bounded public BTC/PAXG Delta India fee snapshots,
  fifteen-minute refresh away from the market actor, one-hour maximum age,
  strict operational-product/numeric validation, atomic small JSON cache.
  Both taker legs plus 18% GST estimated for the exact entry/stop/target. A
  declared cost allowance below that estimate, expired fees or a mismatched
  contract blocks new Delta entry notifications. This is not historical actual
  fees, a funding/slippage guarantee, or an account-specific discount model.
- Added `SignalReview` as the app's shared operational coordinator. Fee checks
  run in `SignalPolicyStore.evaluate` before atomic risk reservation. Delivery
  rechecks them. Existing owner-scoped batch limits and idempotent reservations
  are retained. Metadata changes bind to a new exact decision key. No additional
  manual configuration fields or second strategy/risk engine were introduced.
- Existing chart details and new outgoing Telegram signals display current fee
  estimate, declared budget, break-even threshold and review ID. Brief includes
  already observed official release timestamps; setup timeframe context stays
  labelled admission-time. Threshold is not a predicted win probability. No
  bulk past-message edits or real Telegram test messages were sent.
- Bounded diagnostic: 2,000 recent transitions, 100 unique setups, 75 reviewable
  with sufficient current fee budgets, 25 cancelled/crossed geometries unreviewable,
  zero numeric under-budget cases. Thus no observed profitability improvement
  is claimed. Original counting error retained with an explicit correction;
  corrected checksum `09693178f860945bce7904b695d4c93736f08cca4f92014e89b5b32eb42cd362`.
- 74 distinct affected Python cases and three Node check files passed (existing
  multipart warning). Tests cover fee expiry/change, contract mismatch, no risk
  reservation on failure, batch caps, subscriber isolation, exact shared chart /
  delivery identity, API wiring, escaping and offline refusal.
- Application only restarted under existing supervisor46256; current app50744.
  Public login HTTP200, ready, queue0, capture healthy, published quote fresh,
  both fee schedules current, loaded operational identity matched. Named tunnel
  unchanged. `signal-review-v1` identity:
  `a43a00fb93ee435c23e428cb5d7d3d9d0c567ce6d72697705f3f7570cdb425ab`.
  Candidate/reference frozen producer hashes still match; benchmark histories
  are not retroactively relabelled by the new operational overlay.
- Release details: `docs/SIGNAL_REVIEW_20261102.md`; health/source proof in
  `artifacts/signal-review-20261102/health-check.json`. Small workspace snapshot
  integrity checked, rollback sources and final 65,971-byte source/evidence archive
  verified in `backups/signal-review-20261102`; archive SHA256
  `697a6cbc0f9db861eee96e879a8ab35243b7a3dc1cdc5bcac7a79d5d183cd0b8`.
  This is not a full market-journal backup. No market history was removed.
- Reliable profitable entry performance remains unestablished. Future work is
  after-cost expectancy/drawdown/execution and separately frozen economic trade
  hypotheses; avoid general interface/forecast expansion or rebranding weak
  probabilities as reliable signals. Live broker orders remain disabled.

## Quiet signal engine / BTC Paper journal fix · 2 November 2026

- User requested the next signal work and asked whether the engine runs and
  why BTC history is empty. Clarification: specifically Paper journal/setup
  history, not the trade tape or Signal results page.
- Read-only live diagnostic found current closed decision evidence and ready
  context across six BTC/PAXG horizons. Last-day proposals and confirmations
  existed, but no new actual paper entries qualified. Latest inspected BTC 15m
  cancellation had net RR ~0.915 vs required 1.5 and passed its permitted chase
  band. Do not loosen rules or equate closed-confirmation candidates with entries.
- Telegram configured, paired and enabled for BTC/PAXG and all six engine frames.
  Fourteen saved deliveries succeeded; zero pending/retry/failed rows at audit.
  No real test messages were sent, no preferences or account thresholds changed.
- Actual global reference history: BTC one 1h paper admission, later suspended,
  no resolved net outcome; PAXG three resolved paper admissions. BTC history
  was not erased. Diagnostic checksum
  `9281354fac4dc28defbaaac327162d18f9144c7dc8c98dc0332614295c80715f`.
- Found UI bug: switching assets while history is open clears rows but never
  reloads. Fixed asset/scope reload, stale-response discard, honest unloaded/error
  state and 30s refresh for an open first page. Default Paper trades filter now
  includes unknown/interrupted/open entries; All finished setups preserves rejected
  setup history. Unknown/incomplete outcomes are not resolved wins/losses.
- Added `setup_history.py` latest-state filtering/pagination and per-market counts.
  Read-only path owns its SQLite connection (2MiB cache, query-work budget), with
  two concurrent readers, outside the market actor. `/api/autonomous/history`
  retains authentication; `scope=all` is the backward-compatible API default.
  New API/JS protocol rejects old-server responses rather than labelling rejected
  setups as paper trades during rollout.
- Shared account panel now exposes memory-only per-asset monitoring/paused status,
  ready horizons, active proposals/eligible entries and subscriber Telegram
  pairing/worker heartbeat. Operational pulse does not claim profitable signals.
- 36 distinct affected Python cases and three Node checks passed; existing
  multipart warning. Source rollback/release archive in
  `backups/signal-history-20261102`, source ZIP SHA256
  `761c5fef59b574a39399cf15bc67c453c604667ec15746860fe920c9564866b6`.
  Docs: `docs/SIGNAL_HISTORY_DIAGNOSIS_20261102.md`.
- App only restarted under supervisor46256, now app3064. Ready, public login200,
  capture healthy, queue0 and fresh published quote. BTC query returns one
  unknown trade, PAXG three resolved. Health proof in
  `artifacts/signal-history-20261102/health-check.json`. Both frozen research
  producer protocols still match. Client should refresh once for JS version79.
- Goal remains reliable/profitable entry signals; this fixes diagnosis/history
  correctness. Profitability remains unestablished and live orders disabled.

## Global signals / news awareness and journal clarity · 2 November 2026

- Latest user asked to simplify UI/news notifications, verify all-asset signals
  and BTC history, and distinguish Entry from Signals. Entry and Signals use
  the same independent engine: toolbar is now Chart setups / Signals · all.
  Developing watches are collapsed separately from qualified entries. Blocked
  assessments keep their actual reasons; expired approvals still fail closed.
- Paper navigation now opens the all-market independent journal. Legacy manual
  paper tools remain explicitly separate. Live read-only diagnosis confirmed
  BTC one interrupted/unknown 1h admission; PAXG three resolved admissions.
  Both had recent decision evidence, no decision feed block and proposals.
  Fifteen prior Telegram deliveries succeeded; no test messages were sent.
- Compact News drawer, local countdown/glow, lazy provider iframe, chart-clock
  timestamps and opt-out News reminders through existing private Telegram outbox.
  Timed reminders are never represented as actual published figures. Persistent
  phase/user/bot keys, install baseline, expiry/reschedule/subscription rechecks.
  Macro reminders go once per subscribed private chat. Existing trade/watch owner
  copies remain unchanged. Normal mode/news settings were not silently switched.
- Official BEA ICS integrated with existing BLS/FOMC schedules for awareness and
  optional account news guard. ISM automated URL redirects to publisher SSO and
  remains unavailable; no bypass/extrapolation. All coverage stays partial.
  Strict automatic-news protection may remain blocked on unavailable sources.
  Forex Factory weekly exports are not republished: its notices require consent.
- Layouts clarifies named saved arrangements. Main maximize control removed as
  redundant; per-chart caption expand/restore and page Focus remain. Global
  signal inbox shares the existing three-second policy poll; background tabs
  pause; histories use bounded independent read-only queries.
- 42 affected Python cases and six Node test files passed. Native browser verified
  BTC unknown trade/PAXG counts and compact News/IST clock. App-only restart
  completed under supervisor46256, app30020, public ready/login200, queue0,
  healthy capture/fresh quote. Named tunnel unchanged. Operational entry-gate
  hash 76d0f061f23c44dd17b0958b3b9dd1bcdf85871d920af7843897a80ed2619e80.
  Frozen candidate/reference producer protocols still match; no strategy edits
  or threshold relaxation. New live news baseline initialized; no reminders due
  during verification. UI final assets v83; refresh the client once.
- Docs: docs/MARKET_AWARENESS_20261102.md. Evidence:
  artifacts/awareness-20261102. Rollback originals/source manifest and consistent
  small workspace backup: backups/awareness-20261102. Not a full market backup.
  Before rollback to an older Telegram sender, cancel queued/retry news-kind
  deliveries only; old sender cannot interpret the new kind. Preserve history.
- Proven profitable performance remains unestablished. Existing frozen economic
  experiments/untouched chronological after-cost tests and forward replication
  remain necessary. This release improves operations/visibility, not forecast
  accuracy or profitability. Live broker orders remain disabled.

## Entry / Watchlist separation and economic feasibility · 2 November 2026

- User remains confused about manual-order trust and requested a reliable profitable
  signal engine plus developing-stage notifications. Answer: screenshot had no
  qualified entry. Neither a watch nor forecast arrow establishes a profitable order.
  Qualified remains operational paper eligibility, not validated live suitability.
- Added entry_readiness.py: same-assessment next condition, closed trigger/retest
  rule, quote/band/cost/net-RR/account checklist, exact levels and expiries.
  Pre-confirmation missing geometry now reports awaiting an assessed quote rather
  than a false contract-binding fault. Real stale/product/fee errors still block.
- Added signal_execution.opportunity: best permitted band price must meet the
  configured net RR under verified current fees + declared costs. Inward-rounded
  economic sub-band; no fee discounts, inflated targets or threshold relaxation.
  Economically infeasible watches are labelled and excluded from new watch alerts.
  It is necessary feasibility, not alpha or a probability of profit.
- Single primary Signals button. Entries, Watchlist and Paper trades are separate;
  no developing card on Entries. Advanced chart analysis retains previous detail
  functionality. Paper candidates show assessed entry/SL/TP/net RR/deadlines.
  Explicit paper-testing / profitability-unestablished notice remains.
- Developing watches preference default false; opt-in private Telegram + browser
  alerts once per setup stage (new watch, confirmation needed, price confirmed).
  Labels WATCH ONLY / NOT AN ENTRY. Previously delivered watches get an ended
  notice. Persistent phase/user/bot IDs, expiry/current-stage/subscription checks,
  no historical recovery/baseline spam. Qualified entry/trade preferences unchanged.
- Fixed explicit geometry:null candidate handling in Telegram signal_rows; regression
  proves cursor advances. Zero explicit-null candidates were found in bounded
  production tail, so do not assert this caused all earlier missing signals.
- Read-only 4,000-transition audit: 228 recent unique latest-state setups, 100
  currently cost-infeasible, 113 pending, ten blocked, five with a potentially
  feasible band. Tail can omit older low-activity setups. Not a historical fill
  or profitability test; possible bands are not current qualified trades.
- 52 affected Python cases and six Node files/eight cases passed. App-only restart
  under supervisor46256 to app36036; public ready, queue0, capture healthy/fresh
  published quote. Entry gate hash
  e3b89d55d624642379d44ca3a501c83e363ca73fe82ff0751a47758e73288cc2.
  Both frozen producer protocols still match. Fifteen past deliveries delivered;
  no watch deliveries/test sends. Owner entry/trade true; developing false.
  UI assets v84. Evidence artifacts/entry-flow-20261102.
- Docs ENTRY_FLOW_20261102.md, read-only script audit_entry_funnel.py. Rollback
  source originals/manifest/small workspace backup backups/entry-flow-20261102;
  not a full journal backup. Cancel queued/retry signal_watch before old-sender
  rollback; preserve all delivered rows/news/trade history.
- No failed learned model promoted. Reliable profitable strategy remains unmet;
  these changes improve necessary economics, presentation and delivery. Do not
  claim this establishes edge or that an ultimate profitable engine was achieved.
  Live broker execution stays disabled; untouched after-cost tests / execution
  stress / forward replication are still required.
