# 0.12 validation — 2026-10-05

## Result

Observatory is running locally with the pinned XM demo collector, Delta PAXG/BTC
collectors, Tiingo reference and continuous analyst. No orders, client account,
paid data subscription or authenticated remote deployment were enabled.

Windows SNTP diagnostic independently measured about +8.15s host clock error.
OS resync returned Access denied. Application SNTP consensus agreed across two
independent services; the running server sampled ~+8.17s correction with ~0.05s
estimated uncertainty. Future-event validation remains at 5s, and history was
not retimed. XM's separately estimated broker session offset remains unchanged.

After restart, live samples showed XM quote age ~0.18s, Delta PAXG book age ~0.82s,
and accepted PAXG/BTC trade channels without clock rejection. XM source clock
residual against corrected receipt was about -0.39s in one sample. These are
individual observed checks, not latency guarantees. Tiingo quotes are accepted
again but deliberately become stale for entry timing between budget-limited polls.

## Automated and browser checks

- Final Python suite: **117 passed**, one existing `python_multipart` deprecation
  warning, ~19s. Executed outside the Windows sandbox because local asyncio test
  sockets are restricted there.
- All **three Node chart test suites passed**; `app.js` syntax check passed.
- New checks: two-source clock agreement, SNTP origin/unsynchronized rejection,
  clock expiry and OS-clock discontinuity, frozen break boundary, later holding
  and failed break, two-sided rejection, gap warmup, stale/offline exclusion,
  immutable assessment deduplication, export replay and timing provenance,
  unchanged broker raw timestamp preservation, broker observation age across
  a Windows clock jump, sampled quote motion/out-of-order handling, and BTC
  isolation from gold source context.
- Isolated headless Chrome: XM Live/Closed/Live inspector, live analyst evidence,
  tick-volume semantics, checked collector clock, countdown and chart canvases;
  switched to BTC and verified a live explanation with BTC-only source context.
  **No JavaScript exceptions**. Screenshots visually inspected at 1600×1050.
- Read-only verification reproduces real recorded market assessments from their
  cited SQLite event revisions, checks input availability, verifies clock hashes
  and finds no raw clock references without a calibration record.

QA artifacts are local under `artifacts/`: `xm-dashboard-v12-qa.json`,
`xm-live-dashboard-v12.png`, `continuous-analyst-v12.png`, and isolated browser
check scripts. They are not shipped as application source or backup secrets.

## Preservation and practical limitations

Pre-change source + consistent database backup verified:
`backups/observatory-20261005T130955Z` (88 source files). The release backup is
created after these notes with `scripts/backup.py`; its checksum manifest covers
the archive and consistent SQLite copy. Secrets and transient artifacts are excluded.

Live analyst thresholds are descriptive rules, not statistically validated entry
filters. Higher XM horizons can be warming up or stale across session gaps; no
unverified calendar fill is used to hide that. XM tick counts remain quote activity,
not traded gold volume. Delta PAXG remains a separate tokenized-gold venue. Tiingo
is a slower reference under the existing allocation. Market/transport/analysis
freshness remain distinct. The analyst does not claim global order flow, CVD,
footprints, optimal SL/TP, perfect entries or a calibrated success probability.

The app remains loopback-only and depends on this PC, the running demo terminal
and network. The collector is read-only by implementation, not a broker-enforced
investor permission. The client execution feed, funded-account cash/risk rules,
secure hosting and future predictive model remain separate work.

See [workflow and calculation definitions](CONTINUOUS_ANALYST.md).
