# Multiscale forecast rollout — 26 October 2026

## Scope

The common forecasting engine now supports per-asset, per-interval multiscale context for Delta BTCUSD and Delta PAXGUSD across the 101 existing chart intervals. Native intervals run in the background; additional intervals are prepared on demand, with at most two computations per worker pass. The BTC 5m minute-conditioned model remains the preferred automatic source. Existing PAXG minute/research sources retain their priority. The common path engine supplies the other views and the market-structure context.

This is **not** a claim that the fitted BTC 5m model has been copied or validated on every market. XM GOLD.i# and Tiingo XAUUSD remain outside forecast admission: their broker session/clock and reference-feed contracts need their own adapters and tests. Their candles are not silently merged into a Delta training set. The user's request for every registered asset is therefore not fully achieved by this release.

## Shared engine

Each asset and target interval uses its own complete candles. Short, medium and broad context spans 4, 16 and 64 target-interval bars: normalized returns, range position, realized volatility, relative volume and a missing-volume indicator. These are rolling scales, not extra independent observations or an average of timeframe probabilities.

A candidate blends 50% context-selected paths with the previous path selection. Up to 24 twelve-bar-separated earlier origins evaluate candle-colour Brier loss, reference-direction Brier loss and scaled close MAE at horizons 2, 3 and 6. At least 12 checks are required, both losses must improve by more than 0.002, and close MAE must not worsen. Otherwise base paths are retained. Candidate labels and calibration checks end before the current issue. No live fitting, large model download or GPU is required.

These earlier observations are a **selection window**, not an independent test or reliability certificate. The criteria can overfit that window. They reduce indiscriminate context weighting; they do not prove future improvement. A formal evaluation of the entire adaptive policy, with selection rerun strictly inside each past origin, is still needed before claiming an accuracy gain.

Colour, direction, close quantiles and representative routes share the resulting path weights. Colour uses literal close versus own open; the price-direction target retains its tick deadband. Invalid nonpositive transformed paths are rejected, not clipped into synthetic candles. Weekly and monthly endpoints retain real calendar boundaries. Advanced live conditioning inherits the saved path weights and has a separate model version. Changed input revisions cannot overwrite a frozen forecast's live context.

The panel adds a compact current-market-structure section. Rising, falling and balanced describe observed completed candles, not future direction recommendations. Stale context is hidden. Existing dark/gold design is retained.

## Coverage and evidence

The compact-cache audit found approximately 249 PAXG daily candles and 1,027 BTC daily candles in the longest respective caches. PAXG therefore has only about eight full monthly periods at most, and BTC about 33. Reaggregation cannot supply the 165+ complete periods required by the current path sampler. Long-interval forecasts can remain unavailable even though their calendar calculations are supported. Missing intervals and future-received revisions are not filled or counted as known input.

Four saved-data smoke checks, confined to the previously reviewed period ending 21 October 08:00 UTC, took approximately 120–125 ms per computation. At those four checkpoints the candidate did not pass all three selection conditions, so the base distributions were retained. No higher hit rate is claimed. The reserved flow study, its manifests and pretrained bundles were not changed.

Tests cover both assets across all 101 interval definitions (202 combinations), coherent OHLC, literal-colour outcomes, future-price/receipt exclusion, inherited path weights, calendar endpoints, missing volume, stale UI masking and live-service isolation. Details are in `tests/test_multiscale_forecast.py` and the existing forecast suites.

The next evidence requirement is per-asset/per-horizon out-of-sample performance of this entire policy, including how often it uses context, probability calibration, baseline-relative error and error after forecast selection. More correlated timeframes alone cannot establish reliable next-candle direction or an exact price path.
