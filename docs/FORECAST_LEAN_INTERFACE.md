# Forecast lean interface — 21 October 2026

The Quant button now shows the leading next-unopened-candle estimate as an
arrow and its unchanged probability, for example `Quant · ↓ 57.2%`. The automatic
outlook uses `↓ Red lean`, `↑ Green lean` or `↔ Flat lean`. Equal leading estimates
show `↔ Balanced`; the button does not attach a single percentage to a tie.
The forming-candle estimate retains its own separate target and timestamp.

This is a presentation change. The evidence-gated `side`, `status`, original
label, source priority, model probabilities, trial criteria and execution
permissions are unchanged. The arrow is not a validation certificate. The
panel retains the experimental status and the validation reason under
“Why this outlook?”. Invalid, stale, replayed, mismatched or unavailable
inputs still cannot supply a current arrow.

## Current timeframe coverage

| Forecast layer | Market | Intervals |
| --- | --- | --- |
| Empirical scenario forecasts / ranges | Delta PAXGUSD and BTCUSD | 1m, 5m, 15m, 1h, 4h, 1d, subject to sufficient fresh contiguous history |
| Fitted close research bundles in the current manifest | Delta PAXGUSD | 5m and 15m |
| Trained completed-minute forming/next candle model | Delta PAXGUSD | 5m parent, after 1–4 completed minutes |
| Registered flow challenger | Delta PAXGUSD | 5m target at the fixed four-minute checkpoint; only eligible for automatic selection after the existing proof requirements pass |

Other chart intervals, including 2m, 3m, 30m, 2h, 3h and calendar frames, do not
inherit a trained forecast merely because their candles can be displayed.
This release adds no forecast intervals and trains no new model.

## Proposed multi-timeframe work, not implemented by this release

Higher-timeframe features could supply trend/volatility context to a specific
lower-timeframe target. Another option is separately tested movement targets
over the next 15 minutes, hour and four hours. These are different tasks from
the colour of each timeframe's next unopened candle.

Do not average or count correlated timeframe probabilities as independent
votes. The same minute prices appear in the 5m, 15m and 1h bars. All features
must share an actual decision cutoff: completed higher bars can be used as
known then; a developing higher bar must use only its recorded prefix. Its
eventual full high, low, close and volume cannot enter an earlier prediction.
Resampling needs explicit UTC/session boundaries and gap rejection.

For a new combined model, freeze a common target, compare against a matched
single-frame control on chronological dates, calibrate before testing, and
evaluate by timeframe and common horizon. Agreement alone does not establish
improvement. The already examined historical outcomes remain development
evidence, not a new independent confirmation set.

Multi-scale/multi-horizon models are a legitimate research direction; for
example [Google's Temporal Fusion Transformer research](https://research.google/pubs/temporal-fusion-transformers-for-interpretable-multi-horizon-time-series-forecasting/)
models local and longer temporal relationships. That research is not proof of
PAXG next-candle accuracy, nor is TFT installed or integrated here.

## Verification

Twelve Node checks passed across `forecast_outlook.test.cjs`,
`quant_desk.test.cjs` and `forecast_research_panel.test.cjs`. They include
unchanged evidence gates/source selection, model-only lean presentation,
red/green/flat/tied probabilities, market/replay isolation and stale-response
handling. The panel was also exercised in a loopback-only browser fixture with
synthetic red, green and balanced estimates. Its screenshot is
`artifacts/quant-lean-v47-synthetic.png`; it is not a live forecast or accuracy
result. The temporary fixture server was stopped after inspection.

The three changed assets are versioned `v=47` in the page. The running app
serves the HTML and static files from disk, so no backend restart is needed.
Existing clients need one page refresh to load the new scripts. Local/public
login endpoints returned 200. Protected static files correctly returned 401
without a login; no user session was acquired or displaced for this check.
The live pilot and flow recorder both reported running without an error, and
the minute/flow manifests retained their pre-change hashes.
