# Signals, news awareness and journal clarity · 2 November 2026

The selected-chart Entry panel and the global Signals inbox read the same
independent engine. They are not separate trading strategies. The toolbar now
calls the detailed view **Chart setups** and the global view **Signals · all**.
Only current qualified entries are displayed as eligible. Developing watches
are collapsed separately, with the actual reasons they cannot enter. Existing
blocked assessments retain their rejection reasons; expired approvals still
fail closed. No account limits or entry thresholds were loosened.

Paper trades now opens the independent journal across BTC and PAXG. All paper
navigation points use that journal. The earlier manual/experimental engine is
available only through an explicitly labelled legacy archive. Its disabled BTC
page is not evidence that the current independent engine is disabled.

## Verified operational evidence

- Both markets had recent closed decision evidence and no feed block in the
  read-only diagnostic. Proposals and confirmation updates were present.
- BTC: one recorded 1h paper admission, suspended; outcome unknown. PAXG: three
  resolved admissions. These are simulations and are far too few to establish
  profitability. Unknown paths are excluded from resolved performance.
- Fifteen prior Telegram deliveries were saved as delivered at the diagnostic;
  there were no pending failures. No real test alerts or synthetic entries were
  sent in this work.
- The app-only restart completed under the existing supervisor: app PID30020,
  public readiness ready, public login200, capture healthy, queue0 and a fresh
  quote at the saved telemetry check. The named tunnel was left running.
- Both frozen producer protocols still match. The operational entry-gate hash
  includes the new calendar helper; frozen strategy producer files were not edited.

## News behavior and its limits

The default news surface is now a compact drawer. Its official schedule follows
the chart's timezone and 12/24-hour setting. The wider TradingView widget is
loaded only when explicitly expanded and unloaded when closed. It is a separate
viewing feed, not the source for automated alerts or account news guards.

The News button updates without opening its panel. Amber means a watched macro
release is within ten minutes; red means the scheduled time has arrived; blue
means an official publication was observed. Reduced-motion preferences disable
the animation. A scheduled-time reminder never claims actual values were
published. Date-only FOMC windows retain their date-only precision.

The existing BLS/FOMC schedules are combined with BEA's official ICS schedule.
The ISM explicit-date parser was fixture-tested, but its live URL redirected
automated access to publisher SSO. That source remains unavailable, without
login, fabricated dates, extrapolation or bypass. All calendar coverage is
explicitly partial. A strict automatic-news guard can therefore remain blocked
when required sources are unavailable; normal mode was not silently converted
to a news-protected mode.

Forex Factory's calendar exposes weekly JSON/XML/CSV/ICS exports, but its notices
restrict copying and redistribution without written permission. No documented
supported full real-time developer API was established in this review. Candlex
does not scrape or republish that calendar. References:

- https://www.forexfactory.com/calendar
- https://www.forexfactory.com/notices
- https://www.bea.gov/news/schedule/icalendar
- https://www.ismworld.org/supply-management-news-and-reports/reports/rob-report-calendar

News reminders use the existing private Telegram outbox. Existing paired users
receive a separate News reminders preference, enabled by default for this
explicitly requested feature. Market/frame filters continue to apply to trade
signals, while news is a shared macro watchlist. Universal news is delivered once
per subscribed private chat, without duplicate owner audit copies. Client-specific
trade/watch owner copies remain unchanged. Older preference clients preserve an
explicit news opt-out. Telegram timestamps remain explicitly labelled IST.

Persistent event/phase/user/bot keys suppress duplicates across restart. Old
publications and already-passed scheduled-time reminders are not replayed on
installation. Each queued reminder is rechecked for schedule/phase, expiry and
subscription before sending. Expired, rescheduled or unsubscribed reminders are
cancelled. An uncertain network send is not automatically duplicated. The live
macro baseline is initialized; no actual reminder was due during verification.

## Interface and resource changes

Layouts means saved named chart arrangements, not a server or trading account.
The redundant main maximize control is hidden. Multi-chart caption expand /
restore controls and page Focus remain available. The global inbox shares the
existing account-check poll (three-second throttle); hidden browser tabs pause
polling. History reads occur only while its journal is open, on dedicated bounded
read-only connections, with independent per-market failure handling and pagination.

## Validation and recovery

- 42 affected Python cases passed; the existing multipart warning remains.
- Six Node test files passed, including three workspace-layout cases. Coverage
  includes live news boundaries, stale cache behavior, explicit ISM dates/DST,
  BEA folded ICS, source failures, private routing, opt-out compatibility,
  restart dedup, cancellation, off-chart setup visibility and BTC journal routing.
- Native browser verification showed the correct BTC unknown admission, PAXG
  journal counts, compact news drawer/IST clock, and the final toolbar labels.
- Evidence is in `artifacts/awareness-20261102`. Rollback originals, manifest,
  source archive and a consistent 48KiB workspace backup are in
  `backups/awareness-20261102`. This is not a full market database backup.
- Before reverting Telegram code, cancel only queued/retry news-kind outbox
  deliveries under the old sender; the earlier version cannot interpret the new
  news message kind. Preserve all delivered rows and trade history.

## What still establishes profitable signals

These operational improvements are not a strategy validation result. Freeze each
economic trade hypothesis and its selection rules; evaluate on chronological
data not already used to choose the model, with realistic fees, spread, slippage,
funding and unknown-path handling. Require the preregistered after-cost expectancy,
uncertainty, drawdown and execution-stress gates, then reproduce the behavior in
forward paper trading. Repeatedly selecting on the same historical period does
not create an untouched test. The frozen experiments and their existing stopping
rules remain the source of those gates. No failed research model was promoted,
and live broker execution remains disabled.
