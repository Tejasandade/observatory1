# Same-venue reference-data experiment — 23 October 2026

**Reliable next-candle direction and a reliable central price path remain unestablished.**
The new candidate failed its acceptance criteria and was not deployed. This is a
completed information test, not a claim that further work cannot help.

## New information tested

The downloaded public Delta India PAXGUSD product metadata identifies contract
123006, index `.DEPAXGUSD` and tick size 0.01. The experiment adds historical
index, mark-price, open-interest and funding observations to the existing price
sequence inputs. [Delta's historical API documentation](https://docs.delta.exchange/#get-historical-ohlc-candles)
describes the mark/OI/funding symbol prefixes; the exact index was verified from
the product response. No private endpoint, trading key or purchase was used.

Thirty-three new features describe synchronized trade/index/mark differences,
reference returns and ranges, relative OI changes, and funding in provider-native
units. They join 209 price/volume inputs. Reference observations stop one full
completed minute before the four-minute forecasting checkpoint. Negative funding
is valid. Missing minutes are not forward-filled. This is final-revision history,
not proof of the time each historical publication was received.

The colour label is the next unopened five-minute candle's own close versus its
own open, with the existing 0.01 neutral band. All flat outcomes remain in the
accuracy denominator. The path target is six subsequent minute closes; it does
not resolve intraminute extremes or the exact tick path. Classification and path
quantiles are separate models, not one joint trajectory distribution.

## Fixed experiment and data quality

The source/configuration/dependency hashes were frozen in study
`reference-f93b1fcf6bf4f17e773b` before fitting. The matched price-only and richer
models use identical estimator settings and identical eligible origins. There
was no post-test parameter search, confidence-threshold reduction or selection
of a favourable subgroup.

- Historical source interval: 1 July–21 October 08:00 UTC, end exclusive.
- Fit before 1 September: **5,860 origins**.
- Probability calibration 1–15 September: **1,336 origins**.
- Whole-path band calibration 15 September–1 October: **1,511 origins**.
- Test from 1 October: **1,779 origins on 20 UTC dates**.
- Cross-boundary targets are purged, and retained six-minute target windows do not overlap.

Index and mark each supplied 161,760 valid minute rows. OI supplied 161,741:
18 minutes were absent and one was rejected because the reported close exceeded
its high. The original malformed response is preserved. Funding supplied 160,320
rows; a complete requested day was empty (2026-10-13 UTC). In total, 115 otherwise
eligible origins were removed for missing reference context. All comparisons use
the same retained cases.

These October outcomes were examined in previous studies. This is an exploratory
comparison, **not untouched independent confirmation**. The reserved
22 October–5 November evaluation window was not opened, fitted or changed.

## Next-candle result

| Model | Correct | Colour accuracy | Brier loss, lower is better |
| --- | ---: | ---: | ---: |
| Existing live model | 814 / 1779 | 45.76% | 0.5711 |
| Matched price-sequence model | 793 / 1779 | 44.58% | 0.5706 |
| New reference-data model | 797 / 1779 | 44.80% | 0.5726 |
| Earlier class-frequency baseline | 804 / 1779 | 45.19% | 0.5985 |

The new model issued only five non-flat calls at the unchanged 60% probability
threshold. Two were correct: **40% accuracy on 0.28% of targets**, far below the
required breadth of evidence. Neither the all-candle result nor that tiny subset
supports reliable direction. Software checks passing cannot change that result.

## Six-close price-path result

| Model | Central MAE | Mean band width | Entire six-close sequence covered | Band score |
| --- | ---: | ---: | ---: | ---: |
| Earlier-residual baseline | 1.1323 | 6.5308 | 76.78% | 7.2068 |
| Price-sequence model | 1.1346 | 5.4160 | 77.12% | 6.1676 |
| Reference-data model | 1.1336 | 5.4132 | 77.29% | 6.1697 |

The new range is better than the broad earlier-residual baseline, but does not
show a significant gain over the matched price-sequence range. The central-line
error does not improve reliably over either control. The four path comparisons
use seven-day block intervals adjusted for multiple comparisons; their detailed
values remain in the report JSON. The full path acceptance criteria fail.

Coverage of a broad uncertainty band is not the probability of following its
central line or correctly predicting candle colour.

## Validation and operation

Fifteen focused tests passed, including future-reference mutation, the exact lag,
missing-context exclusion, synchronized basis, negative funding, next-own-open
labels and a synthetic perfect-score test that still refuses to call exploratory
history independently reliable. The saved-model audit passed **97 checks**:
source and raw-page hashes, reconstructed features and targets, loaded-model
prediction parity, independent basis calculations, metrics, intervals, acceptance
outcomes and unchanged live-model manifests.

The four reference histories and compressed raw responses total 19,955,194 bytes;
the study artifacts total 5,097,337 bytes (about **25.1 MB combined**). Research
used one CPU thread, lowered priority and memory guards. It did not run in the
live request path. No new model dependencies or giant checkpoints were installed.

The initial service check found the app absent after the Windows reboot at
20:54:56 IST. The old supervisor PID had been reused by an unrelated Windows
process; that process was not touched. The existing launcher restored Candlex,
with local login HTTP 200, the public sign-in page verified in a browser, and
fresh flow records being saved. The model test did not restart the app.

## What remains before another direction test

The unchanged published-flow hypothesis now has **284 usable checkpoints across
three qualifying UTC dates**, from 609 checked origins. Its registered development
minimum remains 2,000 checkpoints across fourteen qualifying dates. No flow model
was trained early and no input/evidence requirements were weakened.

This is a distinct candidate information source: receipt-time queue changes and
aggressor pressure, rather than the completed-minute reference summaries tested
here. It still needs sufficient data and an evaluation on separate dates. A
verified historical tape for this exact venue/contract could accelerate that
work, but no such archive was acquired in this experiment. There is no justified
promise that the next candidate will succeed or a date on which reliability will
be achieved.

## Saved artifacts

- `data/forecast-research/reference-f93b1fcf6bf4f17e773b/report.json`
- `data/forecast-research/reference-f93b1fcf6bf4f17e773b/plan.json`
- `data/forecast-reference-20261023/manifest.json`
- `artifacts/reference-f93b1fcf6bf4f17e773b-audit.json`
- `artifacts/published-flow-readiness-20261023-reference.json`

```powershell
.tools/forecast-research/Scripts/python.exe scripts/audit_reference_forecast.py data/forecast-research/reference-f93b1fcf6bf4f17e773b --output artifacts/reference-audit-NEW.json
```

Completed experiments and prior audits cannot be overwritten by these commands.
