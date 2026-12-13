# Conditional next-close forecast — release 49

This release improves **PAXG 5m closing-price ranges and their chart display**.
It does not establish improved next-unopened candle-colour accuracy, a reliable
directional signal, an exact path, or profitability. Existing colour models,
their reliability gates and the registered flow study remain unchanged.

## Client experience

Refresh the page once. In Quant, **Next close** shows a blue range bracket over
the next candle's time window, a gold median close and the target closing time.
This is a closing-price range, not a candle high/low envelope or a route price
is expected to trace. **Scenarios** retains the separate historical examples.
Previously selected Scenarios preferences are retained; choose Next close to
switch the view.

PAXG 5m conditional ranges update after each of the first four completed minutes
of the forming candle. Each issue remains frozen; subsequent checkpoints create
new issues with explicit timestamps. During the first minute, stale inputs,
gaps or rejected inputs, the existing completed-candle range remains the fallback.
Other supported chart intervals keep their existing forecasting models and use
the clearer next-close display. This new trained model is not claimed for BTC,
other timeframes or incomplete tick data.

The green/red arrow remains the largest selected colour estimate. The panel now
also reports its separation: 49.2% green versus 48.3% red is labelled
**Near-balanced estimates · 0.9 percentage points**, rather than implying strong
conviction. This descriptive display does not relax any evidence threshold.

## Model and causal inputs

Three shallow histogram gradient-boosted regressors estimate the 10th, 50th and
90th quantiles of the next unopened 5m candle's **close minus the latest completed
minute close**, normalized by volatility known before the forming candle.
The existing 65 price/total-volume/prefix features use 240 preceding minutes and
only the completed prefix. No hidden historical aggressor sides, limit orders,
stop orders or future target opens are manufactured.

The fixed model has 80 stages, at most seven leaves per tree, and one training
thread. Crossing quantiles are sorted. A separate preceding calibration period
fits a nonnegative residual correction for each minute checkpoint. This follows
the quantile-plus-residual approach discussed in
[Conformalized Quantile Regression](https://papers.neurips.cc/paper_files/paper/2019/hash/5103c3584b063c431bd1268e9b5e76fb-Abstract.html).
Market time series need not be exchangeable: this implementation makes **no
distribution-free future coverage guarantee**. Nominal and measured coverage
are displayed separately. The
[scikit-learn quantile example](https://scikit-learn.org/stable/auto_examples/ensemble/plot_gradient_boosting_quantile.html)
also distinguishes nominal intervals from measured held-out coverage.

## Fixed historical comparison

Study **0fb9d38b9877ed51dd8f** used the existing PAXG minute caches. Training ends
before 1 September 2026, calibration precedes 1 October, and the final test ends
21 October at 08:00 UTC. Target ends are purged across boundaries. Training is
capped at 48,000 rows; calibration has 11,448 rows. The test contains 1,892
distinct parent/target times at four checkpoints, **7,568 checkpoint rows**.
These are dependent repeated predictions of the same targets, not 7,568
independent candles. Seven-UTC-day paired blocks and a four-comparison family
allowance are used for interval-score differences.

These dates/outcomes were inspected in earlier project studies. This is
exploratory chronological evidence on provider revisions, not untouched history,
a receipt-time replay or live-forward validation. The reserved later-data study
was not extended, consumed, reset or fitted by this experiment.

The equally informed baseline uses the latest completed minute mark and
phase-specific empirical residual quantiles from the same preceding calibration
month. The new model reduced mean interval score at every checkpoint:

| Completed minutes | Targets | New coverage | New width | Interval score, baseline → new |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1,892 | 78.12% | 5.995 | 9.529 → 8.941 |
| 2 | 1,892 | 78.17% | 5.542 | 8.996 → 8.463 |
| 3 | 1,892 | 77.91% | 5.077 | 8.204 → 7.781 |
| 4 | 1,892 | 79.12% | 4.941 | 7.700 → 7.351 |

Interval score penalizes both width and misses; lower is better. The improvement
is approximately 4.5–6.2% versus this baseline. Family-adjusted paired intervals
for improvement were positive at all checkpoints. Median absolute error changed
very little versus the equally informed mark baseline. There is no demonstrated
large point-price or directional advantage in that comparison.

An additional audit compared the existing frozen completed-5m fitted range on
the same targets. Eight parent times lacked a valid 60-bar incumbent context,
leaving 1,884 matched targets per checkpoint:

| Completed minutes | Old MAE → new MAE | Old coverage → new coverage | Old interval score → new |
| --- | ---: | ---: | ---: |
| 1 | 2.012 → 1.883 | 76.01% → 78.08% | 9.980 → 8.962 |
| 2 | 2.012 → 1.795 | 76.01% → 78.13% | 9.980 → 8.482 |
| 3 | 2.012 → 1.649 | 76.01% → 77.87% | 9.980 → 7.797 |
| 4 | 2.012 → 1.565 | 76.01% → 79.03% | 9.980 → 7.370 |

These cutoffs differ: the new model knows later minute prefixes. The improvement
therefore combines fresher information with a different estimator. It must not
be described as architecture-only superiority or 79% candle-direction accuracy.

## Runtime, audit and recovery

The application uses explicit numeric JSON inference, with no sklearn/NumPy,
pickle, remote API or new dependency in capture. The artifact is 40,799 compressed
bytes / 143,624 expanded bytes. The loader verifies its hash, path boundaries,
dimensions, finite values, tree edges/budgets and the price-range evidence
contract. Invalid inputs, tick mismatch, stale prefixes, excessive feature drift
or an expired model pause the conditional estimate and retain the earlier range.

Separate immutable `price_range_issues` and `price_range_outcomes` tables retain
the issue, source hash, baseline and later result. Scores require all five target
minutes. Gaps stay unknown; outcomes reconstructed after a process restart are
excluded from the recent forward summary. Coverage and interval score are
grouped by model and checkpoint. A small sample does not certify reliability.
Research exports include both tables.

Only `price-range-current.json` was added. The minute, flow and completed-candle
model manifests retain their earlier hashes. No live orders are connected.
To roll back, move the price-range manifest aside and reload the supervised app;
the existing completed-candle model becomes the fallback. Retain the issues and
outcomes for audit rather than deleting them.

Verification: **53 backend tests**, **19 interface checks**, and **93 saved-study
audit checks** passed. The UI was inspected using an explicitly synthetic fixture,
including the near-balanced label and the next-close bracket. The fixture server
and its successful preview tab were closed afterward.

Artifacts:

- `data/forecast-research/price-range-0fb9d38b9877ed51dd8f/plan.json`
- `data/forecast-research/price-range-0fb9d38b9877ed51dd8f/report.json`
- `data/forecast-research/price-range-0fb9d38b9877ed51dd8f/predictions.npz`
- `artifacts/price-range-0fb9d38b9877ed51dd8f-audit.json`
- `artifacts/conditional-close-v49-synthetic.png`

Final deployment verification is saved in
`artifacts/conditional-close-v49-completed-deployment.json`: local login returned
200, unauthenticated quant access remained 401, the public browser displayed its
normal login form, and the event journal advanced. Real PAXG 5m minute-three and
minute-four range issues were recorded, with execution disabled. The supervisor
reported running/capture active with no error. Archive restoration took roughly
ten minutes during this reload; that existing startup cost remains a limitation.
HTTP health and these initial live issues do not establish forecast accuracy.
