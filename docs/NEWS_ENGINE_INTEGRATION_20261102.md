# News connected to entry decisions · 2 November 2026

Known official releases now participate in the same per-account entry assessment
used by client watches, independent-entry cards and Telegram admission/delivery.
This is risk/data qualification, not a claim of better profitability or a
directional interpretation of a headline.

## Available sources

The bounded official-release cache reads the Federal Reserve, Bureau of Economic
Analysis and Bureau of Labor Statistics RSS endpoints every 15 minutes. The
initial check found Fed and BEA reachable, with BLS returning HTTP 403.
Compatible request headers that still identify Candlex fixed BLS access. The
final live check found **all three RSS providers current**, and scheduled BLS
and FOMC sources current with 23 timed BLS events and two date-only FOMC windows.
The BLS-specific `US-Eastern` timezone alias uses New York daylight-saving rules.
Manual imports still require UTC or a supported IANA timezone; ambiguous DST
times are rejected. Calendar observation times follow the network response.

The interface shows each provider's availability; one unreachable provider
does not conceal the reachable feeds. Failed/stale
feeds cannot be presented as complete or current coverage.

Sources: [Federal Reserve RSS](https://www.federalreserve.gov/feeds/feeds.htm),
[BEA release feed](https://apps.bea.gov/rss/rss.xml),
[BLS RSS documentation](https://www.bls.gov/feed/).

Only official titles, links and publication/observation metadata are retained.
The first observation of a new item is timestamped after its network response.
An unchanged item keeps its previous first-observation time across refreshes.
Malformed cached data cannot raise through the entry engine. Impact remains
unrated and trade direction unset; these feeds supply neither a complete global
calendar nor a licensed actual-versus-consensus surprise dataset.

## Two separate controls

- **Known published releases:** enabled by default in Normal and prop modes,
  independently of calendar setup. A relevant economic/policy publication in
  the last six hours adds a protection window extending through first receipt
  plus the configured after-news delay. A late feed item cannot be treated as
  if Candlex knew it before receipt. The control can be disabled per user in
  Settings → News protection. If enabled feeds are all stale/unavailable, new
  entries pause rather than receiving a false news qualification.
- **Reviewed scheduled-event protection:** existing Normal-mode opt-in and
  prop-profile restrictions remain separate. They require fresh review and
  calendar coverage through the declared holding window. Known RSS releases
  do not certify this coverage or replace missing firm-specific rules.

During the 30 minutes after a protection window, enabled post-news checks require
a fresh completed native 1m candle starting after that window, positive provider
activity, an assessed quote whose market/receipt times both follow the candle's
receipt and are within five seconds, and the existing spread-to-risk limit.
The candle's observed direction is context, not a buy/sell vote. Provider activity
can be venue volume or a broker activity proxy; it is not automatically order flow.

No newer price is substituted into an old queued message. The new assessment
retains source/quote identity, account revision and gate implementation identity.
Reads do not reserve capital; blocked notifications cannot reserve admission risk.
Reference paper simulations retain their original entries and remain distinct
from each account's current eligibility. Live broker execution stays disabled.

## Verification and release limits

The focused test suite covers publication/receipt causality, per-provider
outages, corrupt caches, default Normal-mode use without calendar forms,
calendar and account isolation, stale/post-reaction quotes, zero activity,
spread rejection, shared watch/admission/delivery assessments and alert routing.
Real-browser proof covers saved controls, the same watch becoming blocked on a
new synthetic publication, per-source status and 390px layout without overflow.
No real test notification or order is sent. The final combined affected suite
passed **149 tests**, including source transport, timezone conversion, corrupt
calendar inputs and post-response observation timestamps.

The small frozen calibration trial resolved **192 endpoint evaluations** across
four asset/interval cohorts and two targets. That is 40 origins for each 1m
cohort and eight for each 5m cohort, over one UTC day. It did not show consistent
calibration improvement and has not been promoted. Reused development data,
overlapping endpoints and this small sample do not establish dependable
next-candle accuracy or a reliable full price path.

The independent paper journal still contains only four admitted reference paths:
three resolved and one unknown. Its fixed validation protocol has no new
post-registration cohort meeting the gate. Software tests and news integration
do not establish profitable trade signals.

Always-on hosting, a full off-machine journal restore, broker-verified account
state and adequate unused strategy/forecast evidence remain outstanding. This
release preserves the fixed reference-strategy protocol and does not reset its
boundary or improve a score by reducing declared costs.

## Deployment evidence

`artifacts/news-integration-20261102/deployment-check.json` records application
readiness, the loaded `paper-decision-v3` identity, an empty processing queue,
and an unchanged reference-strategy protocol. The initial focused news suite
passed 87 tests; a separate affected runtime suite passed 49 (overlapping counts).
The final combined suite after the BLS fixes passed 149 tests.
Browser proof and screenshots are retained in the same artifact directory.
The final source snapshot is identified in the deployment proof. Source snapshots
do not provide complete journal recovery.

The final 192-endpoint calibration trial also has a standalone restore-verified
archive, `backups/calibration-shadow-20261101/evidence-bounded-trial.zip`.
Its verifier recomputes the scores without opening the production database.

An offline compact replay mode was added after deployment for larger entry-rule
development. It omits chart timelines and write-only scratch evidence while
preserving entry/exit arithmetic. The chart's default replay is unchanged. Its
affected replay suite passed 28 tests, and saved 1,800-candle PAXG trade/rejection
paths match the detailed replay exactly. This changes the offline research
module identity, not the fixed live reference-strategy protocol. Earlier reports
retain their original code hashes and must not be labelled current-code matches.
