# News and session context · 1 November 2026

## Delivered

The chart strip has **News** and a live **Sessions** button. News opens a compact, dismissible panel with Economic calendar, Official releases and Sessions tabs. Each chart's Display menu has its own Trading sessions controls.

The economic calendar uses TradingView's supported free economic-calendar widget, with its attribution retained. US, euro-area and UK events are initially selected with medium/high importance. The provider supplies the displayed consensus, previous/actual values where available and event-importance controls. It keeps its own display time zone; Candlex's UTC/IST clock does not change the embedded provider's clock. A forecast in the calendar means the economic-release consensus, not a forecast of gold/BTC price direction. Future releases have no observed actual value yet.

The iframe is created only while the calendar tab is open and is removed on tab change or close. Its direct cross-origin document uses the provider's own origin, not the Candlex application origin. No third-party script runs in the Candlex chart document. The chart route alone permits `frame-src https://www.tradingview-widget.com/embed-widget/events/`; script/connect sources remain self-only, other pages retain their original policy, and Candlex remains unframeable. No accounts, Candlex cookies, keys or signal records are sent to the provider.

The official releases list reads the Federal Reserve's public RSS feed. Only title, link, publication time, observed time and a descriptive category are retained. It does not copy article bodies or invent impact ratings, sentiment or trade direction. The tested public source returned HTTP 200 and two releases within the current 14-day window. Empty results never imply that no market news exists.

## Free-source boundary

The calendar widget is a display source, not a structured API for the engine. Candlex does not scrape/copy its private data endpoints or read the iframe to populate automated trades. Forex Factory and Investing.com are linked for reference. Forex Factory's published notices restrict redistribution of calendar schedules/data, so its public weekly export was not silently republished. Investing.com's embeddable calendar returned HTTP 403 from this workstation; TradingView's supported widget rendered successfully.

Existing automatic BLS/FOMC schedules and the user's reviewed calendar remain the inputs to per-account News protection. BLS remains unavailable from this workstation and the FOMC schedule is date-only. The news panel and entry cards explicitly identify incomplete structured coverage. Enabling News protection still fails closed on missing/stale reviewed coverage. No news guard, prop profile or execution mode is silently enabled or loosened.

No subscription was purchased or API key requested/stored. A licensed, machine-readable actual/forecast feed would be needed before numeric news surprises can automatically qualify trades. The free widget alone does not supply that permission or data channel.

## Sessions

Conventional local weekday liquidity windows:

| Window | IANA time zone | Local time |
| --- | --- | --- |
| Sydney | Australia/Sydney | 08:00–17:00 |
| Tokyo | Asia/Tokyo | 09:00–18:00 |
| London | Europe/London | 08:00–17:00 |
| New York | America/New_York | 08:00–17:00 |

These are defined liquidity windows, not official exchange hours, bank-holiday calendars or proof of available liquidity. Weekdays use each city's local date: Sydney Monday may begin on Sunday UTC. Crypto can trade throughout weekends. Session shading is independent on each chart and does not modify candle timestamps. Windows adjust to each city's DST rules, including March/October weeks when UK and US changes differ. Shading is bounded to views <=35 days and cached by visible-day range; broad daily/monthly views retain the session clock without costly background rendering.

## Entry/trade improvements

At candidate/paper admission, immutable context now includes:

- Active sessions at that time, with local clocks and next boundaries.
- A caution if the nearest ready closed higher timeframe opposes the entry.
- Missing/stale higher-frame context and incomplete news coverage.
- Known scheduled releases overlapping the plan's possible holding window, with a five-minute review buffer. This observation does not override stricter per-user firm windows.
- Recent official monetary-policy headlines observed before admission. Newer cached headlines cannot leak backward into an earlier decision.

Trade cards show a compact context-review count, with the actual reasons and admission-time sessions inside setup details. These observations do not become invented success probabilities or override the strategy/account gates. Existing entry geometry, cost assumptions, frozen stops/targets and paper behavior remain intact. Old cards are not reconstructed after the outcome.

The next signal experiment should address the measured admission problem: the previous 18-cohort baseline had 280 next-open attempts outside the entry band and 201 failures of cost-adjusted reward/risk. Test a declared confirmation/entry-timing variant on a larger frozen dataset with an unused validation period. Evaluate net expectancy after costs, coverage and drawdown by session; session overlap or a news headline is not an independently validated edge. Do not widen chase bands or move targets after entry to manufacture successful trades.

## Efficiency and checks

- News cache is overwritten atomically, <=80 headlines/14 days, <=300 KB on read; source response capped at 500 KB. No article archive, ML service or database migration.
- RSS refresh is off the market loop, once per 15 minutes; staleness/outage is visible and old cached releases remain dated.
- The page reads one initial context snapshot; further context polling runs only while the popup is open. Session clocks update every 30 seconds; chart session calculations are bounded and cached.
- Python regression coverage: 124 distinct tests passed across entry/replay/news/session, access control, prop rules, calendar and Telegram paths. JavaScript checks cover DST, weekends, maximum ranges, structure/replay, pane controls and notifications.
- Real offline Candlex UI was exercised with an isolated in-memory historical dataset and a separate headless browser. Provider calendar returned HTTP 200 and displayed real event rows. Session controls appeared on both charts, outside-click dismissal and iframe disposal worked, and the panel had no page overflow at 390px. No real account writes, orders or test Telegram messages were sent.

## Provider references

- TradingView widget documentation: https://www.tradingview.com/widget-docs/widgets/calendars/economic-calendar/
- TradingView widget formats: https://www.tradingview.com/widget-docs/widget-formats/
- Federal Reserve RSS: https://www.federalreserve.gov/feeds/press_all.xml
- Forex Factory notices: https://www.forexfactory.com/notices
- Investing.com supported calendar widget: https://www.investing.com/webmaster-tools/economic-calendar
