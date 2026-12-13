# Gold Observatory 0.21.0

Display now includes light/dark mode, custom candle/wick and chart colours, and an optional sampled Delta resting-depth heatmap. Individual drawings accept RGB colours. Candle previews remain visible during a brief close-admission delay and series tails update incrementally. Historical total volume is visible beneath captured buy/sell bars; missing splits remain unavailable. See [appearance and depth](docs/CHART_APPEARANCE_AND_DEPTH.md).

Price alerts now observe Delta's displayed bid/ask as well as standalone broker quotes. Browser sound/desktop controls, persistent recent-trigger notices and private Telegram delivery are available. Alert ownership controls client visibility and notification destinations; see [alerts and reading the heatmap](docs/ALERTS_AND_HEATMAP.md).

Owner-side `Download-PAXG-History.cmd` / `Download-BTC-History.cmd` download available native OHLC/total-volume histories to a compact resumable cache and CSVs. The cache now supplies local chart history directly, separately from live decisions. See [download details](docs/HISTORY_COVERAGE.md#downloading-the-available-candle-history).

Chart history improvements and verified coverage: [HISTORY_COVERAGE.md](docs/HISTORY_COVERAGE.md). Panes now have saved resize ratios and Full view / Restore. Footprint mode keeps price candles visible outside captured history or at low zoom. Calendar views label partial coverage without changing confirmed research inputs.

A private research and market-observation workspace. Delta PAXG is a tokenized-gold
perpetual venue; XM GOLD.i# is a separate broker CFD feed. Neither is COMEX data.

The chart workspace now supports 1-4 simultaneous independent panes, a viewport
inspector drawer, curated interval groups, paired candle-pressure estimates and
captured Delta aggressive buy/sell activity with numeric values and SMA 20.
Captured footprint and seconds / received-trade tick views are available with
explicit unverified coverage. Unknown side, restart gaps and identical-receipt
ambiguity remain visible. These chart views never replace provider candle volume
or the native research features. Historical minute/higher bars page on demand.

Price alerts test fresh observed same-market quote crossings once. There is no
broker execution, email delivery or validated success probability. See
[chart workspace](docs/CHART_WORKBENCH.md) and [client guide](docs/TRADER_GUIDE.md).

## Start after a restart

For the protected client pilot, double-click `Start-Pilot.cmd`, wait for
`artifacts/pilot-status.json` to say `running`, then use `pilot-link.html`.
Each newly created tunnel has a new URL. Keep MT5 connected. Owner access on the
same PC remains at http://127.0.0.1:8765/, with the owner sign-in required.

`Start-Observatory.cmd` remains a loopback-only development launcher. Do not use
it behind a public tunnel: it does not automatically select private pilot mode.
The launcher uses Python on PATH and loads the optional Tiingo token from Windows
current-user DPAPI encryption. Optional token failures no longer prevent XM and
Delta startup. Keep the console running; Ctrl+C stops capture.
It is not an installed Windows service and does not start automatically at login.
Alternatively run `python -m gold_observatory serve` with credentials in your
environment. Use `--offline` to inspect persisted observations.

Python 3.11+ is required (3.12 tested). Install dependencies with
`python -m pip install -r requirements.lock.txt` if needed.
No Node build, external font, browser API key or CDN request is required.

## What is working

- Select drawings directly, drag their bodies or anchor handles, lock them, and
  remove them using Delete/Backspace or the Delete button. Changes remain audited
  revisions; removal archives the drawing. Settings open explicitly below the plot.
- Fibonacci retracements/extensions with custom ratios, colors and right extension.
  Configurable EMA periods 1–500 and colors. EMA/activity preferences persist locally.
- Click Activity bars to hide/show its pane and reclaim price-chart space.
- Custom MTL FVG/C1/C2 state rules and highest available enabled frame selection
  from bounded local archives (including 2H by default), exact UTC A/B anchors,
  future-B observed-leg context, visible source/coverage diagnostics, optional
  outside overlaps, selectable zones and reversible per-zone hiding. Optional
  FVG origin-candle zones are explicitly labelled an experimental OB proxy.
- Taller chart canvas with a slim drawing rail, collapsible inspector and Focus
  mode. Live bid/ask freshness stays visible inside Focus mode.
- Temporary price/time/pip/tick ruler; explicit Long/Short tools with independently
  draggable and numerically editable entry/stop/target prices and
  configurable reward/risk. No sizing, order submission or probability claim.
- Optional chart-only EMAs (defaults 20/50) and previous completed UTC-day high/low overlays.
- Yellow flag explanations on hover and in the candle inspector. Flags mean
  descriptive prior-range break/rejection or ATR/body expansion rules, not buys/sells.
- Local archive browsing: Older candles and UTC date navigation. Pages return at
  most 300 chart bars, read at most 740 native bars per archive, and the browser
  retains at most 3,000 chart bars. Clear extra history releases those bars.
  No provider download or live-engine replay is triggered by chart browsing.
  Historical bars are final stored revisions, not a point-in-time replay.
  Full chart guide: `docs/CHART_GUIDE.md`.

- Compact navigation/market header and collapsible drawing settings.
- 23 chart intervals from 1 minute through calendar months and 1 year. Additional
  views are derived locally from native capture, require entire contiguous
  periods, and explicitly report omitted incomplete periods. Weekly boundaries
  are Monday UTC; calendar months/quarters/years follow UTC calendar boundaries.
  XM preserves estimated broker-session boundaries rather than forcing UTC
  boundaries. Long intervals can be empty when insufficient source history exists. Native
  capture and paper rules remain the original six resolutions.
- Synchronized lower chart pane: volume, open interest, or OI change. Inspector
  bars cover up to 40 intervals ending at the inspected candle. Delta OI uses
  its public `OI:PAXGUSD` history feed and retains raw provider units; no assumed
  conversion to contracts and no inferred buying/selling direction. Missing
  activity stays unavailable; it is never forward-filled. OI is a separate
  observation journal and is not currently input to paper rules.
- Main paper panel contains only pending/active plans. Signal history includes
  expired, cancelled, suspended and closed plans, with status filters, search of
  loaded rows, 30-row pagination, and historical entry/stop/target overlays.

- Independent Delta PAXGUSD candles, displayed depth, live trade receipts and
  explicitly labelled REST samples. PAXG is not spot XAU/USD or COMEX futures.
- Optional Tiingo XAUUSD reference quotes/OHLC, kept separate from Delta.
- TradingView Lightweight Charts 5.0.8, vendored locally with its license and
  attribution: crosshair, pan, wheel/pinch zoom, price-scale resizing, fit/latest
  controls and expanded chart mode. This is not the full TradingView terminal.
- Draw horizontal levels, trend lines, price zones and A–B methodology legs with
  chart clicks. Select to rename, recolor, redraw or archive. Geometry persists
  in market time/price and is audited through append-only revisions.
- MTL closed-bar adaptation: selected-leg gap zones, midpoint, C1 and C2 overlays
  across enabled native/derived frames. See `docs/MTL_REVIEW.md` for deviations.
- Candle evidence, multiple horizons, displayed bid/ask and freshness, manual
  semantic zones, pattern markers and feed-health diagnostics.
- Autonomous experimental paper plans on 1m, 5m, 15m, 1h, 4h and 1d: explicit
  entry band, stop, target, expiry, no-chase cancellation and outage suspension.
  These are research hypotheses, not high-probability trading recommendations.
- Separate paginated historical importer and fixed-rule chronological evaluation
  against a momentum baseline, with delayed fills, stop-first ambiguous bars,
  partition-boundary purging, cost sensitivity and descriptive block bootstrap.
- Raw JSON, normalized events, feature revisions, drawing history, paper-ledger
  transitions and reproducible exports. Live projections retain 600 bars/frame.

## Chart workflow

1. Select the instrument/timeframe; check market timestamps and health.
2. Use Cursor to pan and inspect; wheel to zoom; drag the price scale to resize.
3. Choose Level and click once, or Trend/Zone/A–B leg and click twice. A label is
   optional. Esc cancels a partially drawn object.
4. Click the drawing or its row under Client Context to edit it. Redraw replaces
   its anchors while preserving the edit history. Archive hides it.
5. Events and MTL toggles control overlay visibility. MTL uses the latest saved
   active leg for the selected instrument. Manual zones remain independent.
6. Paper signals and historical diagnostics are below the chart. A historical
   candle inspector does not rewind the other panels to that historical time.
7. Use the interval dropdown for all chart views. The activity dropdown changes
   the lower pane; click either pane to inspect a candle. OI change is the
   interval's close minus open, not an inference of directional participation.
8. Open Signal history to inspect old plans. Historical Chart overlays include
   their terminal status and are context only, never renewed trading alerts.

## Tiingo quota and credentials

On 3 October 2026, the supplied token successfully returned XAUUSD quotes and
several candle resolutions. The provider subsequently reported that the account
had exhausted its hourly request allocation. This does not support reliable
scalp latency. A shared conservative budget now defaults to **40 requests/hour**
across all seven Tiingo tasks; a 429 pauses the entire account path for one hour.
With this default each channel can refresh only every several minutes. Delta
continues independently. No spot volume or inferred cross-market confirmation.

`TIINGO_REQUESTS_PER_HOUR` may be increased only to a verified account allocation.
A higher number does not buy a plan or grant entitlement. No paid plan was bought.
To change the key, run `scripts/Set-TiingoKey.ps1` and restart the launcher.
The encrypted key is in ignored `.secrets/tiingo.dpapi`; it requires the same
Windows account/machine. It is not included in source backups. `.env` files are
not auto-loaded. Never include a token in browser code or request URLs.

## Research commands

```powershell
python -m gold_observatory history --frame 1m --days 7
python -m gold_observatory history --frame 1h --days 180
python -m gold_observatory evaluate
python -m gold_observatory export artifacts/study-001
python -m gold_observatory verify artifacts/study-001
python -m pytest -q --basetemp artifacts/pytest-check
```

History uses `data/research.sqlite3`, separate from live `data/observatory.sqlite3`.
Each evaluation writes an immutable timestamped run with trades, hashes and a
report under `artifacts/research/`; `latest.json` is the UI's current report.
The historical execution approximation differs from the quote-driven live paper
ledger. Neither proves executable profitability. See `docs/V02_RESEARCH.md`.

## Save and restore

The pre-change v0.1 baseline is in
`backups/baseline-v01-20261003T143132Z/`. It includes source.zip, consistent SQLite
snapshots and SHA256.json. ZIP checks and SQLite integrity checks passed.
Run `python scripts/backup.py` for a new verified source/database snapshot.
Backups are local: they do not protect against losing this drive.

To recover, stop the server and extract source.zip into a **new directory**. Copy
its matching `observatory.sqlite3` into that directory's `data` folder. Install
its pinned dependencies and start it there on an unused port. Preserve the
current directory; never overlay an older database onto a running service.
Encrypted credentials are intentionally separate and can be re-entered.

## Operational boundaries

One private workspace per instance, one market writer. The pilot has an
authentication layer and temporary protected public tunnel; there is no order
execution, production 24/7 service, Windows boot task or production security audit.
Capture requires an awake computer, running processes and connectivity.
Full-journal startup replay, synchronous SQLite writes and unbounded raw retention
still need operational work before large unattended deployments.

Provider-corrected data and ordinary market closures require careful treatment.
Closed bars are not developing candles. The venue trade stream is unsequenced;
no complete cumulative delta, true trade VWAP or hidden institutional intent is
claimed. Data storage/display rights and the client's execution feed must be
confirmed before commercial deployment. No licensed COMEX feed has been purchased.
