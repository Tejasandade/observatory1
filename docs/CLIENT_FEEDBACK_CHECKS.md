# Client demo feedback fixes - 6 October 2026

Scope: chart rendering, layout, truthful activity labels and client onboarding.
No provider replacement, feed normalization change, trading threshold change,
account action or paper-capture enablement.

## Findings and changes

- Actual public snapshots contained 600 Delta BTC candles, so the blank chart
  was not explained by missing BTC data. Browser reproduction stretched the
  gold price scale manually, then switched to BTC. Auto-scale remained off;
  the BTC close mapped to about -1,173,031 pixels, outside the plot.
  Market/timeframe changes now restore price auto-scale. Activity market/frame/
  mode changes also reset their independent scale without altering source values.
- Main content was capped at 1,800 pixels in a 3,440-pixel viewport. It now uses
  the available viewport width, with a bounded inspector on ultrawide screens.
  The navigation can scroll instead of forcing horizontal page overflow.
- XM source tick counts varied: 65 distinct readings among 100 closed bars,
  range 63-213. These were not copied equal values. Counts can be visually less
  variable than Delta contracts because they measure different activity.
  XM selection now says Broker tick activity, hover says Broker ticks, the
  activity pane is 130px rather than 100px, and its note gives the latest closed
  value. No tick count is relabelled as executed gold volume.
- A protected Guide link opens the 11-page PDF. It covers each feed, inspector
  metrics, provisional/confirmed evidence, yellow flags, chart tools, horizons,
  independent versus client-thesis entry, costs, paper states, examples and
  unavailable tools. Rule constants are not advertised as optimal values.

## Verification

- Three chart Node files passed: live display (including XM tick semantics),
  chart math and zones. Chart desk syntax check passed.
- Actual public headless browser tests at 3,440px, 5,120px and 1,366px switched
  PAXG -> XM -> BTC -> XM. The final strengthened tests also fixed the PAXG
  activity scale manually before switching; both scales reset correctly.
  Last candle coordinates remained inside the plot, 600 bars were present,
  varying activity was preserved, no JavaScript exceptions and no horizontal
  page overflow at the final 5,120/1,366 checks.
- At 5,120px, content used 5,105px (vertical scrollbar accounts for 15px).
  At 1,366px, content used 1,351px. Inspector remains bounded.
- The PDF denies anonymous requests with 401 and returns application/pdf after
  sign-in. Text extraction verifies all eleven sections; all eleven pages were
  visually inspected, with detailed inspection of the live inspector and final
  independent-engine page. No clipped rows or overflowing pages.
- Evidence: artifacts/client-markets-before.json, client-chart-qa.json,
  client-chart-qa-5120.json and client-chart-qa-1366.json; isolated screenshots.
  Test credentials and browser profiles remain excluded from source archives.

The existing public URL and credentials were preserved. The collector/backend
did not need a restart; users should reload the page to load the updated browser
code. This is tested against our browser/viewport emulation, not a claim of
physical testing on the client's curved monitor. No predictive edge was validated.
