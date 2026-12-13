# Chart workstation 0.7

Focus fills the workspace with the chart. Inspector toggles the evidence sidebar.
Esc cancels a drawing, closes drawing settings and exits Focus. Fit shows loaded
bars; Latest returns to the last 100. Home selects the earliest loaded candle,
End returns to latest, and + / - zoom when an input field is not focused.

Click a drawing's line, border or body to select it. Drag its body to translate;
drag square handles to change anchors. A–B handles move in time; click its shaded
region to select it, then drag a clear part of that region to shift both ends.
Click Settings for the properties panel below the chart; it never opens by itself.
Lock prevents accidental pointer movement. Delete/Backspace or Delete removes the
selected drawing from the chart while preserving its audit revisions. Drawing
selection and stored coordinates survive live polling; selection itself is not
persisted across reloads. Right-click a drawing selects it without modifying it.

Fib uses two anchors: 0 = B, 1 = A, price = B + (A − B) × ratio. Properties accepts
2–16 unique ratios between 0 and 4 with positive projected prices. Add 1.272/1.618
for extensions. Flip the anchor prices for the opposite direction. This is manual
geometry, not a price prediction. All frames / Extend right are per-drawing options.

Click Activity bars to toggle the lower pane. Its mode, visibility, EMA periods,
colors and overlay choices are saved in this browser, without provider credentials.

## Yellow dots

The Flags switch controls these markers. Hover gives the flag names; clicking a
candle shows its definitions in the inspector. They are descriptive heuristics:

- Upper/lower range rejection: high/low crossed the prior 20-bar extreme and the
  close returned inside that extreme. This is a measurable sweep-like pattern,
  not proof of stop hunting or hidden liquidity.
- Range break: close above/below the prior 20-bar extreme.
- Expansion: range at least 1.5 times prior ATR and body at least 70% of range.

The prior reference excludes the marked candle. Missing intervals reset warmup.
No dot means no qualifying rule, not that a candle is safe or unimportant.
Dots do not assign a probability, identify institutional intent, or issue orders.

## Measurements and plans

Choose Ruler and click two chart points. It reports USD change, percentage,
elapsed minutes, captured candles, configurable pips and venue ticks when the
product specification is available. Set the pip size under Overlays: $0.10 is
the initial display convention, not a universal broker gold-pip definition. It
does not change prices or assume that the broker's XAUUSD equals Delta PAXGUSD.
Gaps are not filled. Clear ruler removes this temporary overlay.

Choose Long plan or Short plan and click ENTRY once. An initial distance based on
ATR and the visible scale places the stop, with the chosen R:R preset placing
the target. This is a placement aid, not a stop recommendation. Three square
handles adjust entry, stop and target independently; body dragging moves all
prices together. Settings below the plot offers exact prices and direction.
Switching direction mirrors stop/target about entry; Save properties applies the
change. Set target from R:R explicitly recalculates the target. Otherwise manual
target stays fixed when entry/stop changes, and actual R:R updates automatically.
Invalid direction/price geometry preserves the saved plan. Plans persist and can
be renamed, recolored, redrawn or archived; no orders are submitted.
Amounts refer to price distance, not account cash risk; no quantity, fees,
funding, bid/ask execution or slippage is modeled by this tool.

## Optional overlays

EMA defaults are 20 (blue) and 50 (gold). Set independent periods from 1–500 and
colors in Overlays. Each seeds from the SMA of the first N
contiguous loaded candles, then updates using alpha = 2/(length+1). Gaps reset
the calculation. Adding older history can change the initial seed; these are
chart context, not stored research features or new validated signal rules.

MTL remains controlled by its rail checkbox. Select the source A–B leg, then
Settings to edit exact A/B UTC times, analysis frames or outside overlaps. New
legs enable all 18 Pine slots plus Current, including 2H. Pine default intervals
restores the source file's daily/4h/1h/Current defaults. Highest available enabled frame
is selected separately per direction/group; unavailable higher frames produce no
invented candles. The status strip reports source, winners, analysis time, missing
history or why zero zones appear. Settings reports per-frame coverage. FVGs have
numbered labels/finite boxes; C1 is solid, C2 dashed. Boxes can extend right.
Hide zone removes that candidate visually; Restore hidden zones reverses it.
Delete with a zone selected hides just that zone. Select an A/B handle or shaded
leg body and Delete to archive the source leg and remove all its derived zones.
Future B is supported using observed closed candles; leg extremes/C1 develop
until the leg finishes. Left coverage/interior gaps still block invented extrema.
Archive analysis reads at most 10,000 native candles per enabled base per archive
and is cached for 60 seconds, independently of live signal processing. It uses
final stored revisions for visual analysis, not a point-in-time research replay.

Overlays also offers MTL origin zones (OB proxy): the full stored first-candle
range of each winning custom FVG. Subsequent candle overlap and a close through
the far boundary are measured states, not proof of institutional participation.
See `MTL_REVIEW.md` for exact formulas, deviations and missing-data handling.

Previous UTC-day high/low uses the last complete daily candle ending at today's
UTC midnight and begins at that boundary. It does not extend levels backward
into earlier sessions. It is a UTC calendar range, not a broker/London/New York
session definition. It is unavailable when the required daily candle is absent.

## Independent current-chart zones (0.7)

The Chart zones menu beside Overlays has separate Chart FVGs and Chart origin
zones (OB proxy) switches. These do not require an A–B drawing and remain visible
when MTL is off or its source leg is archived. Changing the selected instrument
or timeframe changes this scan; it never chooses a higher timeframe. It reuses
the same custom State detector as A–B MTL, including skipped inside candles,
wick resets and closed-bar confirmation. It is not a generic adjacent-three-bar
FVG implementation. C1/C2 are deliberately excluded because there is no selected
leg extreme in this mode.

Only the most recent 600 complete chart bars are scanned (fewer on derived
intervals when native coverage is limited). No provider requests, archive scans
or paper decisions are added. Missing intervals reset detection. The server
caches results until the candle inputs change and retains at most 120 recent
candidates; the chart displays at most 10/20/40 chosen by the user. Counts, missing
intervals and observed-through time appear in the menu. Adding older candles to
the browser does not enlarge this detector window. The left edge initializes
state from retained data; patterns originating before that window are unavailable.

FVG states: untouched, partial (observed overlap), filled (observed far boundary
reached/crossed) and unknown gap. These are OHLC observations, not evidence of an
order fill. Origin boundaries use the full detector first-candle range: untouched,
overlapped, invalidated (subsequent close strictly beyond the far boundary) or
unknown gap. Filled FVG and valid origin are separate states. Missing candles may
hide earlier fills or invalidation, so nonterminal states become unknown gap.
Times record the confirming/observing candle close; availability uses actual
receipt times. Candles may have been received much later as historical data.

Open / uncertain hides filled FVGs and invalidated origins independently; All
recent includes them in muted colors. Boxes start at confirmation, not before
the pattern was known, and end at the first observed terminal event or latest
observed close. Click a box to inspect its prices/states without opening settings.
Delete / Hide zone hides that candidate's two layers locally; Restore hidden
under Chart zones reverses it. This does not delete evidence or change any leg.
Visibility/filter/count/hidden IDs persist in this browser (200 hidden IDs max).

Results include chart-fvg-v1, detector/proxy versions, instrument, timeframe,
input digest including receipt timestamps, confirmation/availability and status
availability. They are latest stored-revision projections, independently
reproducible from candle inputs, not persisted point-in-time signal features.
No edge, probability or institutional participation is inferred from these boxes.

## Lightweight history

Older candles reads up to 300 additional chart bars from the live journal and
existing research archive using read-only SQLite connections in a worker thread.
Date navigation reads a bounded page ending at the selected UTC period, while
live quote and signal processing continue independently. A native-read cap of
740 limits work on derived/calendar intervals. There is no automatic downloading
while dragging and no full history replay into the live MarketEngine.

Each database supplies its latest stored revision per native interval; overlapping
archives select the most recently received revision. Features use up to 20 prior
contiguous rows. Gaps and incomplete derived periods are excluded. Missing old OI
stays unavailable. History represents final stored knowledge and must not be used
as a point-in-time backtest without the separate research controls.

The browser keeps at most 3,000 candles with matching feature/OI data. New live
rows take precedence; exceeding the cap removes the oldest cached rows. Clear
extra history returns to the bounded live projection. Dates outside the stored
coverage return an explicit empty result. No new provider entitlement is assumed.

## Useful client workflow

1. Confirm the instrument and quote freshness. Delta PAXG is a tokenized-gold
   perpetual; match any eventual execution analysis to the client's broker/feed.
2. Read higher-timeframe context and previous UTC-day range, then draw the
   client's levels independently of the autonomous observation engine.
3. Inspect flagged candles: actual rejection/break behavior, prior ATR, body,
   close location and participation. Use venue volume/OI as observations.
4. Measure the move and draw a manual risk plan to compare stop distance and
   reward geometry. This does not establish whether the trade has an edge.
5. Browse old examples with the same rules, then test proposed hypotheses in
   the reproducible research pipeline before treating them as reliable signals.

Potential next additions: local level-cross alerts, correctly zoned session
ranges and a link from each pattern to its historical research evidence. Complete
footprints, cumulative delta and volume-at-price require sufficiently complete
licensed trade data; OHLC volume is not enough to manufacture those views.
# Live display (0.9)

The chart includes a separately labelled forming preview and candle-close
countdown. Hover always shows candle volume, even with Activity bars hidden.
Last trade and bid/ask have distinct labels. Research, inspector statistics,
EMAs, MTL and chart-zone detection use confirmed closes; forming volume is a
provider snapshot. Countdown tooltip includes UTC and browser-local close times.
Provider clock discrepancies are shown. See [live workflow](LIVE_WORKFLOW.md)
for meanings, examples and data limitations.
