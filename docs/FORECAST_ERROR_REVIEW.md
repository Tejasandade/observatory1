# Forecast error audit and footprint repair — 25 October 2026

The current model has not demonstrated reliable next-candle direction or a reliable central price path. This audit found a concrete candle-target construction defect and repaired a separate trade-history display failure. It does not promote a model or enable execution.

## Why the 45.76% result has not improved

On the same 1,779 previously examined targets, the frozen model scored 814 correct (45.76%), versus 804 (45.19%) for its prior-frequency baseline. The exploratory paired seven-day-block 95% interval for that advantage is -1.83 to +3.13 percentage points. This does not establish an advantage.

Raising the existing confidence threshold did not resolve it. At 55%, only 77 cases qualified: 50.65% correct versus 55.84% for the same-case baseline. At 60%, only one case qualified. Reporting that one case as reliable accuracy would be misleading.

The price-path audit also does not show better central accuracy: the reference model's six-minute-close MAE was 1.1336 versus 1.1323 for the last-price baseline. Band coverage concerns the six observed minute closes, not the full intraminute path.

Full frozen-model diagnostic: `artifacts/forecast-error-analysis-20261024/REPORT.md`. Its protocol, input hashes, class confusion, daily scores and individual outcomes remain alongside the report. Some artifact directory names predate the current session date and are retained for provenance.

## Candle target defect and verified correction

Delta's zero-volume minute candles can carry a previous price. A traded five-minute candle opens at its first execution; an empty first minute does not define that opening.

Comparing the same 1,779 targets with the saved native Delta India PAXGUSD five-minute candles found:

- 104 wrong reconstructed openings. Every one had a zero-volume first minute; its first positive-volume minute opening matched the native candle.
- 59 differences in the reconstructed high-minus-low range.
- 66 changes in red/flat/green labels after the opening correction, plus three separate floating-point boundary corrections: 69 changed labels versus the original study.
- No differences in the original closing prices or total volume.

`gold_observatory/delta_research_targets.py` now constructs traded OHLC from positive-volume source minutes, requires every minute and its known volume, and uses decimal comparisons. Entirely empty candles require consistent carried prices. Missing intervals, unknown volumes and malformed prices are rejected.

`scripts/audit_corrected_delta_targets.py` verifies this construction against the saved native source pages and writes a new immutable target artifact. **All 1,779 reconstructed OHLCV rows matched** within the declared decimal comparison tolerance of 0.000001. The output is `artifacts/forecast-corrected-targets-20261025/targets.csv`; source and code fingerprints are recorded in its protocol and report.

The output explicitly distinguishes literal candle colour (`body_sign_label`: close versus its own open) from the older three-class task (`one_tick_label`: changes within ±0.01 are neutral). These are different targets; three native candles differ under those definitions.

The unchanged frozen predictions score **807/1,779 = 45.36%** against corrected one-tick targets, versus 44.80% for the unchanged baseline. This is a rescoring of old predictions, **not** a newly trained model or a performance improvement. All previously published model manifests and studies were preserved. No reserved future outcomes were read by these research scripts.

These source candles are final provider revisions. Matching another timeframe from the same provider is an aggregation check, not independent execution-tape verification or a receipt-time replay.

## Why footprints and captured activity disappeared

On 25 October the app logs showed `/api/order-flow` requests taking approximately 114–276 seconds. The browser abandoned requests after eight seconds and retried; server requests queued behind a shared reader lock. The initial history query grouped the entire retained trade tape before applying its small result limit. Real captured BTC and PAXG buy/sell trades were present in the database.

The history query now finds the requested nonempty buckets by indexed backward seeks before aggregation. It still includes every saved receipt in those buckets, including archived receipts. It preserves sparse history and does not replace missing trades with OHLC estimates. Reads have a four-second SQL budget; busy readers reject quickly with a retry response. The browser backs off after failures, retains already received data, and exposes a retry status.

On the saved database, a BTC 120-candle five-minute query took about 0.74 seconds and a four-candle query about 0.07 seconds. Eleven Python trade-flow tests and the JavaScript flow conservation/rendering checks passed before launch. These timings are a local measurement, not a guarantee under every load or large monthly footprint.

Offline collection gaps still have no measured buy/sell split. A venue total is not enough to reconstruct which side traded at each price. Footprints remain explicitly marked as captured data with unverified completeness.

## Next research experiment

1. Rebuild training and calibration targets with the verified venue construction; explicitly choose literal colour versus a neutral band before fitting. Audit historical input aggregation too. This turn generated the corrected target artifact; it did not retrain or change the served model.
2. Keep the same chronological price-only control before testing new features. Avoid selecting a favourable subset from these already inspected dates and calling it validation.
3. Test additional measured order-flow information with receipt timestamps, gap rejection and same-venue matching. The latest readiness audit has 352 usable origins across five UTC dates; only three dates have at least 50 usable origins. Its predefined minimum is 2,000 origins and 14 qualifying dates. This is an engineering readiness threshold, not proof of predictive value. Offline gaps cannot be manufactured from candle totals.
4. Freeze the candidate and its calibration/abstention rules before examining an untouched evaluation window. Report accuracy against a same-case baseline, probability loss, coverage, day-block uncertainty and path error. A model is served as reliable only if this evidence supports it.

Public historical trade/order-book archives could accelerate step 3 only if the exact Delta India market, side semantics and coverage are verified. No suitable archive was acquired or paid for in this audit.

Reproduce the correction without changing earlier outputs:

```powershell
.tools\forecast-research\Scripts\python.exe scripts/audit_corrected_delta_targets.py --output artifacts/forecast-corrected-targets-NEW
```
