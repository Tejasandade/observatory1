# Forecast reliability review — 22 October 2026

**Reliable next-unopened candle direction and a reliable future price route have
not been achieved.** This review does not publish a replacement model or change
any qualification threshold.

## What the screenshots show

The immutable issue at 17:04:07 IST assigned 51.87% to red for the candle opening
at 17:05 and closing at 17:10. The venue candle opened at 4,072.1 and closed at
4,078.1: green. The issue at 17:09:05 assigned 52.29% to red for 17:10–17:15;
that candle also closed green. Both are real model misses.

The native five-minute labels and labels assembled from five one-minute candles
agreed for all 72 matched candles in the six-hour check. The screenshot examples,
their original issue identifiers and venue OHLC are retained in
`artifacts/forecast-screenshot-checks-v50.json`.

## Recorded performance

The read-only audit checked 831 current-model issue records in one SQLite
snapshot. It found no checkpoint, receipt-timing, target-boundary, duplicate,
hit-score or probability-loss calculation defects in those records. Missing
outcomes and restart reconstructions were excluded. Each checkpoint is a
separate comparison; the same candle is not counted four times in one headline.

| Completed minutes before issue | Targets | Correct | Accuracy | Checkpoint baseline |
| --- | ---: | ---: | ---: | ---: |
| 1 | 192 | 88 | 45.8% | 48.4% |
| 2 | 192 | 89 | 46.4% | 48.4% |
| 3 | 194 | 88 | 45.4% | 49.0% |
| 4 | 196 | 91 | 46.4% | 49.0% |

These are two UTC dates of live-issued outcomes, not a claim of statistical
certainty. All four checkpoints also have worse Brier loss than their saved
checkpoint baseline. There were zero calls at the existing 70% selection
threshold. Passing the record-integrity audit cannot turn these results into
predictive reliability.

The complete bounded report is `artifacts/issued-next-audit-20261022-v50.json`.
It can be reproduced without changing the live database or restarting capture:

```powershell
C:\Python312\python.exe -m gold_observatory.forecast_ledger_audit --output artifacts\issued-next-audit-NEW.json
```

Use a new output filename. Older audit reports are retained. Forming-candle
accuracy and closing-range coverage are different tasks and are not substituted
for next-unopened red/green accuracy.

## Changes made in this review

The Quant panel now displays the selected model's actual next-candle hit rate,
denominator and minute checkpoint beside its outlook. It explicitly distinguishes
that measured hit rate from the current model probability and reports whether
probability loss beats the checkpoint baseline. Another model's score, another
checkpoint, and forming-candle results cannot populate this display. The requested
probability arrow remains an estimate, not an evidence certificate.

Broken text encoding in the HTML shell was repaired. These static changes can
load on a browser refresh; the application was not restarted to deploy them.
The four existing model-manifest hashes are unchanged.

Verification: five audit tests and sixteen interface checks passed. The recorded
score display was inspected in a loopback UI fixture; its candles and range were
explicitly illustrative. That preview is not a demonstration of predictive
accuracy. The temporary server and tab were closed afterward.

## Service restoration and remaining work

At the start of this review, neither the app nor its supervisor existed. Local
connections were refused and the public endpoint returned 502, despite a stale
status file saying running. The existing private launcher restored the missing
supervisor. The local login returned 200, unauthenticated quant access remained
401, and the public browser showed the normal login form. No development reload
was performed after restoration. The prior process termination cause is not
established by the available logs. Restoring availability is not proof that all
future disconnections are fixed.

The previous joint direction/path experiment and the longer historical direction
tests failed their acceptance criteria. Another parameter search on those same
inspected targets cannot provide independent confirmation. The remaining useful
route is to evaluate genuinely additional causal information, such as the
published book/received-trade flow already being recorded, against the identical
price-only control, then confirm a frozen candidate on separate dates. Collection
is active, but that dataset does not yet meet its registered development-readiness
requirements. It must not be backfilled by inventing historical order flow from
OHLC or by lowering acceptance gates.

The separate frozen candle candidate can still be checked on newly downloaded
dates without keeping this laptop running continuously. Its reserved confirmation
window ends 5 November at 05:30 IST. It may fail too; neither that date nor more
training guarantees a reliable directional model.
