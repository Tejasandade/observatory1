# Validation — Gold Observatory 0.11

Date: 2026-10-05. Local Windows Python 3.12, XM demo terminal already logged in.
No real-account orders, passwords, paid feeds or client-account data were used.

## Automated checks

- Full Python suite: **106 passed**. One pre-existing `python_multipart`
  pending-deprecation warning remains. Windows asyncio requires local sockets;
  the sandboxed run stalled in socketpair creation, so tests were rerun outside
  that restriction. This was an environment restriction, not a passing test.
- JavaScript syntax checks passed for app, chart desk and entry desk.
- New tests cover quote local-observation timing; later-bar and 30s admission;
  wrong source identity/server/symbol, negative counts and clock rejection;
  native broker boundaries and shifted calendar aggregation; preservation of
  legacy event hashes; source isolation; forming inspector; no traded-weighted
  proxy from tick counts; reproducible export/replay; per-source failure gating;
  explicit skip of estimated-clock execution diagnostics; labeled older
  references during finalization; and equivalence of bounded/full startup
  projections with out-of-order observations and timestamp ties.
- The full source journal is retained. Bounded startup still replays every
  candle revision and repairs features. Indexed raw/event reads avoid scanning
  large market-message bodies for dashboard counts/projection selection.

## Actual terminal and browser checks

- Isolated official MetaTrader5 5.0.6231 connector attached to the explicitly
  pinned demo installation. All six native intervals returned 600 bars.
- Bid/ask, forming Bid OHLC and broker tick counts were received; symbol
  specification values matched the manually verified CFD specification.
- Independent UTC check showed a candidate three-hour mapping with an additional
  residual near eight seconds. Mapping remains estimated; packet guard is 15s.
- Verified test did not return usable depth, trade real volume or aggressor flow.
  These are unavailable capabilities, not synthetic inputs.
- Isolated headless Chrome loaded XM, rendered the chart and live inspector,
  switched to Closed, restored Live and reported **zero JavaScript exceptions**.
  Tick-volume labels, quote/spread, countdown, older-reference note and unavailable
  OI were inspected. The desktop computer-use helper failed to initialize its
  kernel assets; this check used a separate headless test profile instead.
- Local HTTP health reported capture running, queue depth zero and XM collector
  healthy. Forming snapshots showed current OHLC and tick counts. Actual measured
  freshness varies with polling, terminal, processing and network behavior;
  polling targets are not guaranteed latency.
- Final release SSE sample: 20 updates over about 10s in the same forming M1
  candle; tick count advanced from 55 to 110 and price changed. Maximum local
  quote-observation age in that sample was 0.79s and OHLC snapshot age 1.80s.
  This is a measured sample, not an ongoing latency guarantee.
- Hidden launcher credential check returned only `Credential available: True`.
  No decrypted token was printed. Optional credential errors no longer prevent
  XM/Delta startup.
- Optional Tiingo live quotes were quarantined by the existing future-event
  timestamp guard (source time more than 5s ahead of receipt). The guard was not
  relaxed or silently shifted. Tiingo candles remain independently checked;
  this quote failure does not block XM/Delta capture.

These checks establish engineering behavior, **not predictive edge**, true UTC
source timestamps, complete order flow, real-account feed parity or execution
quality. No probability or perfect-entry model is validated. Broker clock/DST,
actual transaction costs, client-account prices and funded-account rules remain
unverified. XM is excluded from historical execution diagnostics and autonomous
paper signals. Live thesis assessments remain explicitly experimental.

Before-change source/SQLite backup: `backups/observatory-20261005T114014Z`.
Release source/consistent SQLite backup: `backups/observatory-20261005T121759Z`
(88 source files, ZIP and SQLite integrity verified). This validation document's
later measured-sample notes are saved in the working source after that archive.
`.secrets` and optional connector runtime are excluded from source archives.
See [demo setup](XM_DEMO_FEED.md).
