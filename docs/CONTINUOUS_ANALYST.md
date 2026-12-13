# Continuous live analyst — 0.12

The analyst runs independently of client drawings. A compact summary stays
above the chart; **Context** opens the full explanation, conditional watches,
scalp/intraday/swing descriptions and separate source health. Switching chart
markets never transfers gold interpretations into BTC.

## How the trader uses it

1. Use XM demo gold for broker Bid price context, or choose a separate venue.
2. Read the headline and measured evidence: developing movement, range size,
   incomplete activity, current spread and the recent sampled quote path.
3. Review **Watch next**: which confirmed range edge matters, whether a later
   close held beyond it, and what would constitute a failed break.
4. Review reasons to pause: missing/stale quotes, unusually large movement,
   spread relative to ATR, widening versus the recent quote snapshot median,
   insufficient history, or opposite measured directions across horizons.
5. Keep the client's directional analysis separate. The optional Entry assistant
   still accepts a versioned thesis; none is needed for continuous observation.

These checks can make entry decisions explicit and auditable. They cannot
guarantee an entry, prevent a sweep, or establish that waiting for confirmation
is profitable. TP/SL in the existing assistant remain experimental geometry;
the new analyst does not invent optimal targets, probabilities or execution.

## Definitions and causal boundaries

`live-analyst-v1` records its parameters and input candle revision identities.
Closed assessments use the latest 27 candles: a 20-bar prior range and up to six
later closes after a break. A break requires a close strictly beyond the prior
range edge. Its range boundary is frozen. Later closes beyond that original
boundary describe persistence; a close to/through it describes failure. Watches
age out after six subsequent bars; this is a descriptive window, not a forecast.
A high/low excursion closing inside describes rejection, never hidden stop flow.

Direction retains `observations-v1`: absolute net movement / total absolute
close-to-close movement over 20 intervals, with a descriptive 0.4 threshold.
ATR uses 14 preceding true ranges, excludes the inspected bar, and requires
contiguous inputs. Gaps reset warmup, including unverified broker session gaps;
no candles are filled to make swing history appear ready. Calendar chart views
retain their display but do not receive a fabricated fixed freshness duration.

Forming OHLC and activity are provisional display measurements. No temporary
bar enters confirmed features, range alerts, research labels or paper entries.
XM holds a just-closed native bar for 30 seconds and requires a later broker bar.
During that window the live inspector can show an explicitly older ATR baseline.

The quote path uses accepted, timestamped book/quote observations, at most 256
per market, with a 60-second window. It reports midpoint change over an observed
8–15-second span, including its actual duration. The spread median needs at least
20 observations spanning 30 seconds. A current spread >=2× that median raises
an attention flag; spread >=10% of ATR is another descriptive cost flag. These
are sampled quotes, not a complete tick tape or aggressor flow. Sampling and
source update frequency affect the median. No signal edge is claimed.

Fresh quotes require source age between -5 and 15 seconds and receipt age
between 0 and 15 seconds. A live explanation additionally needs a forming
snapshot <=10 seconds old and usable collector/UTC health. The browser flags
an explanation update older than 10 seconds as paused. Confirmed context has
its own source-period freshness test and can remain available without live quotes.

## Sources work together through context, not merged prices

| Source | Current role | Excluded claims |
|---|---|---|
| XM demo GOLD.i# | Primary broker gold prices, tick counts, spread, range/structure | Client execution parity, traded gold volume, verified DOM/OI, COMEX |
| Tiingo XAUUSD | Budget-limited OTC reference and independent confirmed context | Tick-by-tick feed, trade volume, guaranteed timely confirmation |
| Delta PAXGUSD | Separate tokenized-gold perpetual price/activity/book context | Global gold flow, broker entry price, proven leading relationship |
| Delta BTCUSD | Independent BTC venue observation and research | Gold evidence or transferred strategy performance |

Each source card separates quote freshness from 5m closed context. Stale quotes
are excluded from live cost conclusions. Broker session alignment remains
estimated, so no cross-source lead/lag claim or synchronized confirmation score
is calculated. Prices are not averaged and different volume measures are not
summed. A healthy Delta PAXG weekend market does not establish that broker gold
is open.

Tiingo retains the conservative shared 40-request/hour cap and 429 cooldown.
Polling targets after bootstrap: quote/1m every 300s, 5m every 600s, 15m every
1800s, 1h every 3600s, 4h every 7200s, daily every 21600s, plus shared serialization.
The reference will frequently be stale for entry timing; its card says so.
There is no automatic entitlement upgrade or paid provider purchase.

## Clock repair without historical retiming

On 2026-10-05, Windows `w32tm /stripchart` measured the host clock roughly 8.15s
behind UTC. Windows refused the OS resync without administrator rights. This
explained Delta/Tiingo future-event rejection; validation was not weakened.

`utc-clock-v1` queries three public SNTP services, requiring two distinct
services agreeing within 0.5s and total estimated uncertainty <=1s. It validates
the echoed request origin, synchronized server mode, stratum, delay/dispersion,
clock stability and a maximum automatic host correction of 60s. The UTC estimate
is anchored to a high-resolution monotonic timer, preventing OS clock jumps from
retiming knowledge timestamps. Checks repeat every five minutes; a check expires
after 30 minutes. Unchecked/expired time suspends entry/paper decision updates.
Capture can continue with explicit clock health; it never claims verified timing.
An initially failed check retries every 15s.

SNTP is unauthenticated; agreement is an engineering check, not certification of
exchange/broker timestamp accuracy. The broker +3h session mapping remains a
separate estimate and its historical validation exclusion is retained.

Raw provider bodies remain untouched. Schema 4 adds original host receipt time
and clock calibration identity to raw rows, with complete calibration records.
The XM worker keeps original Windows/broker clocks; its normalized observation
times are translated by the packet's recorded collector correction. The v2
worker also records monotonic observation/receipt times so an OS clock jump
cannot make an unchanged quote appear new. Existing
events, rejected packets and feature identities are not retimed or rewritten.

## Research and operations

One immutable market assessment is recorded per newly admitted live native
close, not per quote/browser update. Bootstrap creates no live alert. Assessments
include availability time, input revisions, version/parameters and an explicit
unvalidated prediction status. Export preserves assessments and clock records;
verification reproduces assessments from cited revisions and checks timing
provenance. Intrabar explanations and the short quote window are provisional;
their full source observations remain in the raw journal, not labeled as trades.

No COMEX subscription, real account connection, orders, calibrated signal model,
genuine XM trade footprint/CVD, order-book heatmap, or AI news inference is added
in this slice. The next useful research step is collecting clean observations
and testing entry filters against chronological outcomes and realistic costs.

Provider references: [Delta public API](https://docs.delta.exchange/),
[Tiingo Forex API](https://www.tiingo.com/documentation/forex),
[SNTP/NTP timing specification](https://www.rfc-editor.org/rfc/rfc5905).
