# Pilot recovery and history update - 7 October 2026

## Verified cause and recovery

After the power/Wi-Fi interruption, the old Quick Tunnel was rejected with
`Unauthorized: Tunnel not found`. The connector process was still alive, so the
previous supervisor incorrectly retained a running status. The client screenshot
showed Cloudflare Error 1016 at that old temporary hostname.

The supervisor now checks for a tunnel rejection newer than its last successful
registration every 30 seconds. In application-login mode it also checks that
the public login page responds correctly. Three consecutive failed public checks
or a stopped process trigger recovery. A failed tunnel creation retries after
backoff; security preflight failures still stop rather than relaxing access.
Temporary URL changes restart the private app with that exact trusted origin.
MT5 is retained. Missed quotes and suspended paper outcomes are not reconstructed.

This is recovery, not uninterrupted hosting. Sleep, shutdown or loss of Internet
still makes this laptop-hosted pilot unavailable. Initial archive replay can
take several minutes. Quick Tunnel URLs can change. Read `artifacts/pilot-status.json`
and `artifacts/pilot-link.html` for the current address, not an old shared link.
A domain with a named tunnel is the later path to a stable hostname.

## Historical candles now served locally

The resumable PAXG download completed through 7 October 2026 07:56:08 UTC.
The following are actual downloaded rows, not elapsed-slot estimates:

| Native interval | Saved rows |
|---|---:|
| 1m | 330,777 |
| 5m | 66,169 |
| 15m | 22,056 |
| 1h | 5,514 |
| 4h | 1,378 |
| 1d | 230 |

The first one-minute candle is 19 February 2026 13:54 UTC. The other intervals
begin at their corresponding native listing-day buckets. The manifest records
requested slots and missing slots, including pre-listing slots. There are 65
missing one-minute slots between the first returned candle and this closed-data
cutoff. No flat candles are invented. CSV exports and the compact database are in
`data/candle-downloads`; the manifest is `PAXGUSD-manifest.json`.

The chart reads this compact cache alongside live/research archives. A page
already covered by saved rows does not request the provider again. The broker
history path also checks its saved archive before requesting MT5. Missing pages
retain on-demand loading. The browser still holds a bounded 10,000-candle working
window; this is not a disk-history limit. Historical imports never seed live
entry decisions or claim point-in-time execution availability.

## Footprints and live panels

Hourly, four-hour and daily footprint queries aggregate all saved receipts in
each selected interval in SQL; they no longer clip these intervals to the latest
50,000 receipts. Buy/sell/unknown cell totals equal the captured total. Smaller
trade views retain their bounded receipt budget. Coverage stays unverified.
Buckets containing recorded outages/restarts or a partial collection start are
labelled Partial capture. Price candles without receipts say No trade capture.

An incomplete footprint price range is not proof there were no trades at the
missing prices. OHLC/total-volume downloads cannot reconstruct missing aggressive
buy/sell trades or past order books. The heatmap remains browser-session sampled
Delta resting depth; cancellations and hidden liquidity are not known.

The six horizon cards now include fresh developing change from open, range and
remaining time alongside confirmed context. Preview measurements are suppressed
when blocked or stale. Confirmed assessments remain tied to admitted closes,
and edge unknown remains the correct unvalidated-model status.

The refreshed 16-page client guide is available through Guide in the private app
and `output/pdf/Gold_Observatory_Client_Guide.pdf`. It explains the independent
XM/BTC engine, separate PAXG legacy paper rules, client levels, higher frames,
cost gates, unresolved outcomes and the difference between legacy OHLC diagnostics
and an exact independent-engine replay. No calibrated forecast was added.

## Validation

- Full Python suite: 210 passed; one existing dependency deprecation warning.
- JavaScript syntax checks and chart-flow conservation checks passed.
- Public isolated owner browser: sign-in passed; unauthenticated data/guide access
  rejected; live timestamps advanced; all six live horizon previews available;
  no fatal state, queue backlog, overflow or JavaScript exceptions.
- A February minute page returned 30 saved candles with downloaded cache
  provenance and no provider request.
- Public hourly footprints returned 11 captured buckets, eight partial,
  zero cell/total conservation error and explicit missing/partial labels.
- The client was not signed in by QA; its separate session was retained.
- All 16 guide pages were rendered and visually checked before publishing.

Evidence: `artifacts/public-recovery-1920.json`,
`artifacts/public-recovery-footprint-1920.png`, and the download manifest.
