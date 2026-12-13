# Compact workstation and measured activity

The previous version is preserved in `backups/observatory-20261003T193205Z`.
No signal or drawing records were deleted. Terminal paper plans leave the active
panel through filtering, while the append-only journal preserves each transition.
History fetches the latest transition for each plan and paginates by update sequence.
Search applies to loaded history, not yet-unloaded pages.

There are 23 chart intervals. Six remain provider-native; the others are chart
projections from validated native candles, with independent resampler version,
source IDs and complete-period checks. They are never admitted as native price
events or additional live signal rules. Volume sums within a complete interval;
open interest uses first open, maximum high, minimum low and final close. OI is
a stock, so its levels are never summed. Gaps and incomplete periods are omitted.

Delta's official API documents historical OI through `OI:${symbol}` at
https://docs.delta.exchange/#get-tickers . Actual public PAXG OI history was
verified on 3 October 2026 UTC. Its ticker labels `oi_value_symbol` as PAXG,
while general descriptions mention contracts. This release preserves provider
OI units rather than inventing a conversion. Raw responses, normalization
version, receipt/interval times, revisions, and raw-message references are saved
in a separate open-interest journal, exported, and reproducible from raw packets.

Activity panes use exactly matching price intervals, with whitespace for missing
data. The inspector never substitutes the latest OI for a historical candle. Its
mini-bars end at the inspected candle. OI change means interval close minus open.
Neither positive OI nor volume implies institutional intent, aggressive buying,
or predictive power. Tiingo XAUUSD has neither volume nor OI in this application.

Polling: Delta OI 1m every 30 seconds; larger native OI frames every 120 seconds.
Closed intervals require a five-second allowance. The application does not claim
tick-resolution OI. Existing price capture and signal evaluation continue
independently; no OI strategy or probability was added.
