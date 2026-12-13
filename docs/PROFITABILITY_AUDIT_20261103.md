# Profitability investigation · 3 November 2026

**Decision: no profitability certification or live-model promotion.** The new
monthly adaptation test did not demonstrate a profitable strategy. No orders
were placed, no live-entry thresholds were changed, and the previous failed
results remain intact.

## Loss attribution

The prior native Delta expectancy model's unchanged actions reconcile as follows.
R is the study's normalized risk measure, not an account return.

| Period · base case | Gross fill-price R | Fees R | Adverse carry R | Net R |
| --- | ---: | ---: | ---: | ---: |
| June calibration | −1.5120 | 0.7375 | 0.2509 | −2.5004 |
| July–August qualification | −9.0897 | 2.4219 | 0.7309 | −12.2425 |
| September–October evaluation | +1.6358 | 1.6658 | 0.6490 | −0.6790 |

Gross fill-price R already includes adverse modeled entry/exit friction. The
qualification failure persists even before commissions and carry. In the later
period, the small gross advantage cannot pay modeled costs. The model forecast
about +0.21R per selected trade in both periods, but realized about −0.306R and
−0.022R respectively. Lowering cost assumptions alone does not repair the
forecast overstatement or establish profitability.

## New correction tested

`rolling_expectancy.py` adds a fixed prior-month evidence check and a conservative
forecast-bias adjustment. The new research runner refits the original shallow
net-payoff learner monthly on the preceding 90 days, ending before a separate
one-month calibration period. All training and probability-calibration outcomes
must be known before their respective boundaries.

The correction subtracts an upper estimate of prior-month prediction optimism,
using fixed seven-day blocks and 4,000 resamples. It can reduce predictions but
never increase them. Publication also requires at least twelve calibration
admissions, ten entry dates, no unknown paths and a positive 97.5% lower estimate
of daily net R. The existing minimum predicted net payoff of 0.15R, native
contract cost assumptions, 24-hour holding horizon, stop rules and stress cases
are retained. No hyperparameter grid or test-dependent threshold search was run.

This is post-study research on previously inspected prices, not untouched
validation or verified broker execution. The methodological correction does
not turn the data into independent evidence.

| Test month | Prior calibration trades / dates | Prior calibration net R | Lower daily net-R estimate | Admitted trades |
| --- | ---: | ---: | ---: | ---: |
| July 2026 | 14 / 8 | +0.4303 | −0.1313 | 0 |
| August 2026 | 27 / 15 | −8.4315 | −0.6836 | 0 |
| September 2026 | 16 / 13 | −5.8188 | −0.3669 | 0 |
| October 2026 | 30 / 20 | −2.2380 | −0.3777 | 0 |

The conservative optimism adjustments for August–October were 0.9550R,
0.8879R and 0.6899R. July lacked enough calibration entry dates to estimate
that adjustment. Every monthly calibration lower bound was negative.

Raw unapproved diagnostic July–October returns were −6.21R, −11.65R, +2.73R
and −12.74R. September's favorable result was not selected to represent the
whole strategy. Zero approved trades means abstention, **not proven profits**;
the required trade counts and positive-return confidence checks failed.

## Verification

Two new tests passed for sample requirements, missing paths, positive-net
evidence and bias corrections that cannot inflate forecasts. A full deterministic
replay refitted all four monthly models and reproduced eight base/stress paths
and the report without overwriting originals. Independent net-R arithmetic had
zero discrepancy. All recorded outcome boundaries passed the purge checks.
No network, live database or broker interface was used by either run.

Artifacts: `artifacts/rolling-expectancy-20261103/` contains the frozen protocol,
all monthly diagnostics, report, loss attribution and replay proof. Both failed
and favorable diagnostic paths are retained. These small studies do not change
the live chart or its notification settings.

Report checksum:
`20d927e333ef85cf04d3714b4ef3c9f3799e966e48ffb1200057590e4eaec5ce`

Replay proof checksum:
`c5fe4d12fb9d805f397d8cbe21530f86d54347cbdc3e128b4fe9c0cf7e4a5e6f`

The remaining requirement is a strategy with repeatable native-contract net
expectancy, confirmed on genuinely new validation data and executable quotes.
More retrospective tuning of these same prices cannot by itself certify that.
