# Actual forecast-model changes — 28 October 2026

The preceding releases clarified targets and held projections but did not improve the numeric predictor. This work changes and trains the model itself. No display files were changed in this attempt.

## Target and inputs

The current PAXG minute model was fitted through July 2026. It uses a one-tick neutral band and the first minute's opening for its labels. That is a different target from the literal body colour of a native traded candle. On the fixed July–October sample used here, 409 of 16,530 target candles have different labels under the new contract; 645 have a different traded opening. The mismatch is measurable, but correcting it alone does not establish a forecasting advantage.

`activity_candle_model.py` uses first/last positive-volume minutes to define native red/flat/green bodies with an exact-decimal zero band. Missing minutes, unknown volumes and inconsistent empty candles are rejected. Fifty-six causal features include multi-scale price/volume context, empty-minute fractions, time since execution, unchanged-price runs and weekly timing. Empty minutes are measured as inactivity; buy/sell sides are never fabricated.

The probability model factors flat-versus-moving and red-versus-green into two trained binary tree ensembles, combining them into one normalized three-class distribution. Forming and next targets have separate models. Training uses 30-day half-life weights, shallow trees, a fixed architecture and earlier calibration. Live inference is portable numeric JSON with no training-library dependency or order authority.

## Completed experiments

1. **Native activity/hurdle model** — `data/forecast-activity/405e8c03be51b40e1280`. Fit: 26 July–20 September; calibration: 20 September–1 October; test: 1–21 October. There are 33,060 prefixes, with 1,894 test origins at each checkpoint over 21 UTC days. At minute four the next-candle model scored 45.46% versus 45.25% for the active model on the same native labels. The late forming target scored 81.68% versus 80.25%; that result must not be substituted for next-candle accuracy.

2. **Causal adaptation** — `data/forecast-activity/adaptive-2689297daad21b8b89e5`. Seven-day class-frequency correction uses only matured outcomes, with a 30-second observation delay, shrinkage, bounded odds ratios and separate state per target/checkpoint. Minute-four next-candle accuracy reached 46.94% versus 45.25% for the active model on the same 1,894 cases. Probability loss improved in point estimate (0.56787 versus 0.57390), but the paired uncertainty interval for that improvement included zero. On nonflat targets, red/green accuracy was 51.74%; a constant red choice on that subset was about 51.49%. This does not establish a reliable directional edge.

3. **Delta reference extension** — `data/forecast-activity/reference-ad2f67dc2c302b65be9d`. Seventy features add Delta index/mark basis, basis changes, index returns, open-interest changes and funding. Only source minutes ending at least one minute before the feature cutoff are allowed. Missing reference grids are rejected. Historical receipt availability remains unverified. Against the activity-only control on the exact matched cases, next-candle hit rates improved by approximately 1.4–2.0 percentage points, depending on checkpoint. The full accuracy, probability-score, trivial-baseline and nonflat checks still did not pass.

All candidates, parameters and source fingerprints were recorded before their respective scores. No failed experiment or existing model pointer was overwritten. These related historical outcomes have been inspected in prior work and during this development sequence; none of these screens is an untouched reliability certificate. Choosing the largest of these scores cannot turn it into one.

## Deployment decision

**No replacement was activated.** The configured admission conditions include baseline-relative accuracy and probability error, paired seven-day-block uncertainty, minimum days/cases and no deterioration in red/green accuracy. The next-candle candidates did not satisfy the full conditions. Isolated improvements in forming candles cannot justify replacing next-candle probabilities. No price-path accuracy improvement is claimed by this candle-classification work.

There is an actual trained model and a substantive hypothesis test here, but the user's objective of reliable next-candle direction and price paths remains unmet. Current candle/activity/reference inputs and these particular models have not demonstrated sufficient evidence. Further changes need a new source of predictive information or a materially different, precommitted forecasting hypothesis, followed by fresh validation. More confidence in the displayed arrows, retrospective threshold changes or repeated parameter searches on this test cannot supply that evidence.

## Reproduction and operational checks

Research modules: `activity_candle_study.py`, `activity_adaptation_study.py`, `reference_activity_study.py`. They use the isolated `.tools/forecast-research` environment, one CPU thread and below-normal Windows priority. The first job initially stopped at its memory guard; it ran after the user freed RAM. Completed experiments refuse to overwrite their reports. Existing flow-study manifests and the protected post-21-October outcome window were not used for fitting or selecting these models.

Tests cover literal target reconstruction, carried-price opens, gaps, missing volume, finite activity features, normalized hurdle probabilities, future-outcome rejection, bounded/expiring calibration state, reference embargoes and future-revision exclusion. The Windows NumPy test fixture uses explicit int64 timestamp arithmetic.

The live Candlex application stayed running in the same process with capture enabled and zero supervisor retries. There was no service restart and no research training inside request handlers.
