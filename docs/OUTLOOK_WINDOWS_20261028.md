# Forecast windows and setup context — 28 October 2026

The chart's next-candle colour estimate, client level watches, autonomous setups and existing paper positions answer different questions. They previously appeared in separate panels without an explicit comparison. The current colour estimate also changed with each completed input, while the drawn path was replaced with the newest issue. A moving projection could conceal how an earlier issue actually performed.

## Shared assessment

`static/decision-outlook.js` consumes the existing automatic source-selection policy. Quant, entry, client watch and paper panels show the same assessment. Each setup is compared with the fresh next-candle estimate for its own confirmation interval, including supported comparison intervals already requested by the dashboard. No cross-timeframe average or combined confidence is computed. Unavailable intervals remain unavailable. Future-dated, terminal and other-market setups are excluded. Legacy active paper plans are also included.

Opposing directions are visible as mixed views, with the forecast target close, setup stage, confirmation timeframe and holding horizon. A difference below ten percentage points between green and red is described as small separation. This is a descriptive UI threshold, not a reliability threshold or admission rule. An open paper position is distinguished from a conditional setup. Agreement does not complete a setup's confirmation, quote, cost or risk checks; disagreement does not overwrite independent rules with an unproven forecast.

## Held window

`static/forecast-plan.js` retains the original common completed-candle path for the selected asset and chart interval. It admits only a fresh issued record with at least two entirely unopened candles. The already-forming candle is excluded from local outcome checks. With the current six-step model this normally leaves five unopened candles: on a 5m chart, a 25-minute target window starting after the forming candle. The exact start and end are retained from the issued intervals, including real weekly and monthly endpoints.

The path's original close medians, close ranges, reference and issue ID remain fixed through that horizon. New candles and quotes update the separate next-candle estimate. The window renews at its endpoint when another fresh issued path is available. The final result is recorded before renewal; a compact previous-window count remains visible. A range breach stays visible through the active window and is not used to replace it early.

The default for browsers without a saved chart-view preference is Held window. Existing explicit view preferences are preserved. Next close and Latest scenarios remain available in the chart-view controls near the top of Quant. The chart paints original medians/ranges and observed closes, including errors. These are candle-close projections, not an exact intrabar route. End-direction scenario shares and next-candle colour probabilities keep different labels and target windows.

At most eight asset/interval windows are stored locally in the browser. This bounds local storage and avoids extra live-service scans, training, downloads or process restarts. Reloads preserve an active window in that browser while storage remains available; clearing browser data removes these local windows. Original issued forecasts remain in the existing server journal. Different browsers can adopt different original issues depending on when they first open the chart; this is not a shared global trading mandate.

The first observed chart close for each target is retained, including after reloads. Later chart revisions cannot erase a recorded miss. Missing candles remain unknown. Candles loaded after a browser gap may be final revisions; these local checks are not independent live validation. Replay, historical chart pinning, stale responses and network errors suppress current decision context and overlays. The saved window remains available for recovery when inputs are fresh.

## Verification and limits

The focused JavaScript suite passed 35 tests. It covers both standalone policies and integrated chart/entry/paper panels, all 101 chart interval definitions, real calendar endpoints, retained source values across updates/reloads, final misses before renewal, future receipt exclusion, bounded/corrupt/unavailable browser storage, other-market isolation, source selection, legacy positions, replay and delayed requests.

No numeric forecasting model, research evidence gate, paper admission rule, live execution setting or backend was changed. This release fixes interpretation, stable presentation and local accountability. It does **not** establish improved next-candle hit rate or reliable exact price paths. That requires new evidence for a forecasting policy on unseen periods, with each issue and its full horizon scored without replacement or selection after the outcome. Forecast coverage remains subject to each asset/interval's existing history and admission support.

Deployment uses static asset version 54. The existing application process remained running with capture enabled and zero supervisor retries. Both local and public login endpoints returned 200. Public script requests without a session returned the expected 401; their authenticated delivery was not inspected through a real browser. Native visual inspection was unavailable because both UI runtimes failed to initialize (`failed to write kernel assets`, Windows error 3). Deterministic DOM/canvas tests and checks against actual issued record shapes provide functional verification, not a claim of completed visual QA.
