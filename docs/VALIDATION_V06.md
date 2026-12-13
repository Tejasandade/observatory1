# Chart workstation 0.6 validation

The prior version and all local databases were backed up and integrity checked
at `backups/observatory-20261004T074601Z` before changes.

## Changes and checks

Final suite: **60 Python tests passed** (`python -m pytest -q`), plus the Node
chart-math checks and JavaScript syntax checks. UTF-8 decoding succeeded for all
33 checked application/static/documentation source files. Existing Starlette
multipart import deprecation warning remains unrelated to these changes.

- Archive MTL projection is independent of the live engine. Tests cover an early
  leg outside the live 600-bar buffer, final revision selection, cache reuse,
  archiving the source leg, missing intervals, future B/observed extremes and
  unchanged live-engine fingerprints/journal counts.
- Manual position schema accepts existing auto-direction/R:R plans. Explicit
  Long requires stop < entry < target; Short requires target < entry < stop.
  Independently fixed targets survive stop/entry updates. Invalid or nonfinite
  prices are rejected without replacing the saved plan.
- JavaScript checks cover measured positive/negative pips, configurable pip size,
  real venue tick units when available, actual R:R from independent prices, and
  incompatible side/price geometry. Existing causal EMA/gaps, history cap, Fib
  and hit-geometry checks remain in the suite.
- Browser checks: new-leg scan included 2H and produced four PAXG zones with
  2H bullish / 1H bearish winners. Finite boxes, numbered labels, C1 solid/C2 dashed
  and optional origin zones were visibly rendered. $17.82 measured 178.20 pips
  at the chosen $0.10 pip convention and 1,782 ticks using the product's $0.01 tick.
- Browser Long test: entry 4170, stop 4160, target 4195; dragging stop saved
  4155.34 while entry/target stayed fixed. Dragging target then saved 4202.55
  while entry/stop stayed fixed. Explicit Short was independently placed and
  edited to entry 4170, stop 4180, target 4140. Test plans were archived afterward.

## Limits

The screenshots compare Delta PAXGUSD to OANDA XAUUSD. No same-feed Pine runtime
comparison has occurred. Closed-only processing, UTC boundaries, Pine lower-TF
sampling and bounded history may differ. OB remains the documented first-candle
origin proxy; the supplied script has no separate OB detector. No probability,
perfect-entry claim, trading recommendation or broker execution is introduced.
