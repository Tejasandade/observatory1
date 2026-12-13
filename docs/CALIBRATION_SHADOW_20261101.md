# Frozen calibration study · 1 November 2026

Candlex's next-candle accuracy and a reliable price path remain unestablished.
This study measures a concrete probability/range calibration candidate. It does
not change the live outlook, entry engine, account settings or Telegram messages.

## Candidate and boundary

The protocol is `artifacts/calibration-shadow-20261101/protocol.json`, checksum
`163aa90e1552032a61c1613ee81ba392c97d8428e439f055b832370d5c9dabf1`.
The production forecast-ledger boundary is sequence **47,374**. Both a higher
sequence and an issue time after registration are required. The model weights,
development-input checksums, implementation hashes, cohort list and evaluation
requirements are fixed before collecting the new test outcomes.

The candidate mixes the base model's probabilities with a previously fitted
class prior and shrinks its price estimates toward the reference close. Separate
chronological development segments fit the prior, mixing/shrinkage weights and
range residuals; labels crossing a segment boundary are purged. This is a modest
calibration candidate, not a new source of market information or an established
directional edge. The exposed development splits are not an untouched test.

Verified development records were sufficient for these four cohorts:

| Asset | Interval | Records |
|---|---|---:|
| BTC | 1 minute | 2,906 |
| BTC | 5 minutes | 564 |
| PAXG | 1 minute | 3,170 |
| PAXG | 5 minutes | 552 |

The protocol also records the 15-minute, hourly, four-hour and daily cohorts as
insufficient development. Existing chart/forecast features for those intervals
are preserved. This candidate does not establish improvements for them.

Development results are mixed. For example, BTC five-minute colour Brier loss
was 0.50356 raw and 0.49753 calibrated, whereas PAXG five-minute colour was
0.67860 raw and 0.74456 calibrated. Lower is better. These are already-exposed
development diagnostics, not evidence of new predictive accuracy. The candidate
has not been selected or revised using the prospective outcomes.

## Prospective recording and scoring

`python -m gold_observatory.forecast_calibration_shadow --watch-seconds 2400`
records a bounded 40-minute sample. It reads the production journal in read-only
mode and writes the separate `shadow.sqlite3`. The command can resume the same
protocol; registration is create-only. A failed/stale app-clock check does not
advance the issue cursor. Both the prediction and its post-commit timestamp
must precede the next target candle's open. Late issues, late disk writes,
changed code and different model versions are rejected rather than backfilled.

Only `multiscale-ohlc-v2` is assessed. The automatic outlook can select other
heads, including live-conditioned and joint-minute models. The study does not
claim to validate those heads or the full automatic-outlook selection policy.

There are two separate endpoint tests per cohort:

- Step 2: next unopened candle colour, defined by its own close versus open,
  with a zero deadband; also that candle's closing-price range.
- Step 6: terminal close direction versus the frozen reference price, with the
  original venue-tick deadband; also that terminal closing-price range.

Every resolved label is traced to the original candle event: correct instrument,
native interval, start/end, completed OHLC, receipt time and scored time. Labels
and raw/baseline Brier scores are recomputed. Restart reconstructions, missing
evidence, incorrect provenance and score mismatches remain unknown.

The paired report measures raw/calibrated/baseline probability loss and colour
or direction accuracy, raw/calibrated/random-walk endpoint error, 80% marginal
range coverage and interval score. Endpoint ranges do not establish the order
of intrabar prices or a dependable six-step trajectory.

The fixed gate requires a closed 30-day issue window, at least 200 resolved
origins over 20 UTC days per endpoint/cohort, at least 95% resolved coverage and
positive adjusted day-clustered bounds for every declared improvement metric.
Ten thousand seeded day resamples use the declared 168-test family adjustment.
This approximation does not eliminate cross-day dependence, regime risk or
selection from earlier experiments. Reports during collection are diagnostics;
there is no automatic promotion or live-order permission, even after a gate pass.

## Independent evidence recovery

`scripts/archive_calibration_evidence.py` packages an online SQLite snapshot of
the small study ledger, its frozen development inputs/code, the protocol and
copies of original source candles and outcomes. Its standalone standard-library
verifier restores the archive, checks SQLite and all member checksums, and
recomputes predictions, labels, probability scores and endpoint errors without
opening the production database. Modified candle evidence must fail verification.

Example:

```powershell
python scripts/archive_calibration_evidence.py --study artifacts/calibration-shadow-20261101 --output backups/calibration-shadow-20261101/evidence-UNIQUE-TIMESTAMP.zip
python scripts/archive_calibration_evidence.py --verify backups/calibration-shadow-20261101/evidence-UNIQUE-TIMESTAMP.zip
```

This recovers research evidence only. It is not a full backup or independent
restore of Candlex's large market journal, workspace, accounts or secrets.
Always-on hosting and a full off-machine recovery destination remain outstanding.

## Verification

The 52 focused forecast/provenance/regression tests passed. Three additional
recovery tests verify isolated reconstruction, rejection of changed candles and
refusal to certify an empty study. Real prospective predictions and outcomes
are now being recorded. A small live sample is not sufficient to establish
reliability; the final report must retain failures and unmet gates.
