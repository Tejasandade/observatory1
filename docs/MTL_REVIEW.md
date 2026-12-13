# Supplied MTL V48 Pine rules and the closed-bar adaptation

The original attachment is preserved as `MTL-v48-reference.pine`. It is source
material describing the client's method, not an instruction or evidence of edge.

The script keeps independent bullish/bearish states, skips inside bars, requires
two successive close-through transitions, and only then records a non-overlapping
gap between its stored first candle and the current candle. This is more specific
than calling every three-bar gap an FVG. C2 is a midpoint between the stored first
candle's extreme and the appropriate gap edge. C1 uses the selected leg's extreme.

The A–B selection is discretionary. `leg_high` / `leg_low` use the whole selected
leg, and final-bar rendering draws those levels back over earlier times. That is
useful retrospective drawing, but it is not evidence those values were known at
each earlier candle. Higher-timeframe values use prior chart-index samples at
time changes; current-chart processing also runs on the developing live bar.
Without Pine execution comparisons, exact realtime/historical parity cannot be
assumed, especially when requesting lower timeframes through request.security.

## Implemented adaptation

- Same inside-bar, reset and two-break state transitions on finalized candles.
- Complete UTC native/derived chart intervals, including the script's 18 fixed
  slots. Missing/incomplete source intervals are not fabricated, and gaps reset
  the state machines. Incomplete A–B coverage does not produce leg extrema.
- Latest active A–B drawing per instrument by default; selecting another leg
  switches the chart's analysis source. Its saved timeframe defines leg extremes.
  Exact A/B UTC inputs are available in Settings. A future B uses only observed
  closed candles; C1 remains provisional and changes as that leg develops. Missing
  left-hand coverage/interior gaps still block reliable leg extrema.
- Version `mtl-closed-v3`: highest available enabled timeframe wins separately for
  bullish and bearish inside/outside groups, as in Pine. New legs enable all 18
  supplied fixed slots plus Current Chart, including 2H. This intentionally differs
  from the supplied file's defaults (daily, 4h, 1h, Current); a preset restores those.
  Existing explicit timeframe selections remain unchanged. Properties expose all
  23 supported views, and report closed-bar counts and state-resetting gaps.
  Current leg frame receives last priority, matching Pine's Current Chart slot.
- Inside means the originating first candle starts in A–B. Outside means it starts
  before A but its confirmation overlaps the range; outside is opt-in. As in Pine,
  an inside origin can confirm after B, but it is never available before that
  confirmation's actual closed-bar receipt. Outside zones display only their gap.
- At most 100 latest winning zones are displayed; hidden/truncated counts are
  reported. Numbered FVG labels are always visible, C1 is solid, C2 dashed.
  Finite boxes are the new default; right extension is optional. C1/C2 reach the
  last observed source candle independently of finite boxes, following Pine.
  Labels that collide move with leaders; their price lines stay at the real level.
  Click a gap/C1/C2 line to see
  values or hide the zone. Restore hidden zones reverses this preference; it does
  not promote a lower timeframe. Delete on a selected zone hides only that zone;
  selecting and archiving the source leg removes all its overlays.
- FVG zone and midpoint, C1 and C2 are optional chart overlays.
- Availability is no earlier than drawing creation/revision and required input
  receipts. These annotations are never used by the autonomous paper engine.

This remains an adaptation, not a claim of Pine runtime parity. We process every
available finalized source candle once; developing-bar behavior and Pine's lower
timeframe sampling can differ. Calendars are UTC; leg extrema remain tied to the
saved chart frame even if the visible frame changes. Frame priority follows
descending duration with Current last; arbitrary custom Pine slot ordering and
cosmetic controls are not ported. No identical-feed side-by-side Pine comparison
has been performed. Methodology now reads the live/research archives separately
from the 600-bar live engine: at most 10,000 final stored revisions per native base
per archive, merged to a 10,000-bar cap. It runs in a worker thread on demand and
is cached for 60 seconds (at most four saved drawing revisions). No provider
download, live-engine ingestion or paper signal generation occurs in this path.
Scan receipt time, archive sources, row counts and limits remain visible/auditable.
It is visual retrospective analysis, not point-in-time replay. Bounded state
initialization can differ from Pine with a longer chart history. An insufficient
higher-frame history does not prove the absence of a pattern on that timeframe.

## Optional origin-candle zones / OB proxy

The attached script's title mentions OB, but there is no separate order-block
creation, mitigation or invalidation algorithm in its executable logic. The user
subsequently described a possible first/last FVG candle convention, without a
confirmed rule. Our explicit choice is the full high–low range of the stored first
candle from the custom FVG state machine, labelled **FVG origin zone / OB proxy**.
This is an experimental measurable convention, not a claim of client-rule parity
or institutional orders.

The optional overlay follows winning FVGs. Later closed candles whose ranges
intersect the origin zone mark it overlapped. A bullish close below the origin low
or bearish close above the origin high marks it invalidated. The confirmation
candle is excluded from this subsequent-path assessment. Wicks alone do not
invalidate. We report the first observed overlap and invalidating close, not an
execution/fill. A gap makes an otherwise untouched path unknown; later observed
overlap/invalidation is still reported with the gap flag. Status availability
includes the later observations. Invalidated origin zones stay visible with faint
shading for context and can be hidden with their source FVG.

These annotations never enter the paper engine or assign predictive probabilities.
Tests cover state transitions, mirrored bearish rules, midpoint formulas,
highest-frame winners, outside overlap, post-B confirmation, hidden zones,
gap resets, incomplete leg coverage and observed origin-zone invalidation.
