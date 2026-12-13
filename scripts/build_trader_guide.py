"""Build the shareable client guide from reviewed, implementation-matched copy.

Uses optional ReportLab/pypdf in the bundled document runtime, not app dependencies.
"""
from pathlib import Path
from html import escape
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'output/pdf/Gold_Observatory_Client_Guide.pdf'
PAGES=[
('Start here: a 60-second reading routine',
 'Gold Observatory helps you make your entry reasoning explicit. It continuously measures the selected market, describes developing conditions and watches experimental entry sequences. It cannot guarantee a perfect entry or prevent every sweep.',
 [
 ('Choose the market you intend to assess.', 'XM demo GOLD.i# is broker gold CFD price context. Delta PAXGUSD is a separate tokenized-gold perpetual. Delta BTCUSD is a separate Bitcoin perpetual. A gold observation is never a BTC signal.'),
 ('Check freshness before interpreting numbers.', 'Look at quote age, OHLC snapshot age, source label and data health. A connected browser can still contain stale market observations. A candle-close countdown is a clock, not proof that new prices are arriving.'),
 ('Read Live first; use Closed for confirmation.', 'Live shows the forming candle, spread and provisional reaction. Closed shows completed-candle measurements. XM confirmation waits for a later native bar and a 30-second admission delay.'),
 ('Read Context and Watch next.', 'Ask: Is price moving efficiently or chopping? Where is the prior range boundary? What would confirm continuation, and what would invalidate that interpretation?'),
 ('Read Entry assistant, then risk geometry.', 'No client drawing is required for the independent assistant. A developing watch is not an entry. Check the named condition, confirmation, expiry, invalidation, quote, spread and cost gates.'),
 ('Use your thesis separately.', 'Client levels adds extra monitoring around an explicit direction, level/zone, target and invalidation. The system cannot see levels left only on your TradingView chart.'),
 ],
 'There is no universal best number. Use same-market, same-timeframe comparisons. A high reading can describe activity or a stretched move; neither means you should buy or sell.'),
('Know what each feed actually measures',
 'Confidence comes from using a feed for what it can measure. More colourful volume bars do not make a source better for the price at which your broker will execute.',
 [
 ('XM demo GOLD.i#', 'Broker Bid candles and live bid/ask. XM Broker Tick Volume counts ticks/quote activity supplied by MT5, not ounces or traded contracts. It is our owner-side demo feed, not a verified match to your funded or personal execution account.'),
 ('Delta PAXGUSD', 'Venue perpetual candles, venue-reported traded volume in contracts, quotes, available depth and recent trades. This is genuine venue activity, but the instrument is a tokenized-gold derivative. It is not global gold volume, COMEX activity or an XM execution price.'),
 ('Delta BTCUSD', 'The same venue-specific perspective for Bitcoin. Its price, volume, book and experimental watches remain separate from gold. Strategy performance on BTC cannot be assumed to transfer to gold.'),
 ('Tiingo XAUUSD', 'Independent OTC reference context. The pilot has conservative request budgeting, so reference quotes can be stale for entry timing. No traded gold volume or centralized order book is inferred.'),
 ('Why XM bars can look alike', 'Tick counts may genuinely be similar when quote activity is steady. Read their numeric values on hover. In a checked 100-bar sample, XM had 65 distinct values, ranging from 63 to 213 ticks. This sample is diagnostic, not a trading benchmark.'),
 ('How to combine the sources', 'Use XM for broker-style gold price/spread context and Delta for its separate venue participation. Treat Tiingo as a dated reference. Compare fresh changes and source-specific structure; do not average their prices, add their volumes or use a majority vote as a proven edge.'),
 ],
 'Our current gold feeds are not CME/COMEX. XM real traded volume, verified broker depth and open interest are unavailable in the connected demo. Unavailable means unavailable, not zero.'),
('Live candle inspector: what is happening now?',
 'Live measurements can change or disappear before the candle closes. They describe the current snapshot, not a completed signal.',
 [
 ('O / H / L / Now', 'Open, highest, lowest and latest candle price so far. XM candles use broker Bid. Buying normally uses Ask; selling uses Bid. Now is not a guaranteed fill.'),
 ('Current spread', 'Ask minus Bid, in price units. Smaller relative to your proposed stop generally means less spread friction. Compare with recent spread and risk distance, not a universal dollar cut-off.'),
 ('Range so far', 'High minus Low. A wider forming range means more movement so far; it does not indicate the next direction.'),
 ('Body / range', 'Absolute Now minus Open, divided by range. 80% means a large body relative to the current extremes. A small ratio means more retracement/wicks; it is not automatically reversal.'),
 ('Current position in range', '(Now - Low) / (High - Low). 90% means near the current high, 10% near the low. The high/low can extend, so this is not a success probability.'),
 ('Upper / lower wick', 'Distance above the body and below the body. A wick shows an excursion and retracement; it does not identify who traded or why.'),
 ('Change from open', 'Logarithmic price change from Open in basis points (bps). One bps is approximately 0.01%; at $4,000 it is approximately $0.40. Sign tells direction, not edge.'),
 ('Prior ATR / range ratio', 'ATR is the mean of 14 prior true ranges; the reference excludes the inspected candle. Range / ATR = 1 means this range equals that baseline. Older confirmed ATR is explicitly labelled during the XM admission delay.'),
 ('Volume or tick count / full-bar mean', 'Accumulated forming activity divided by the prior completed-bar mean. At 10% elapsed, 0.2x is not a fair full-bar comparison. It is not time-normalized or a prediction of final activity.'),
 ('Progress / snapshot age / forming OI', 'Progress is elapsed interval time. Snapshot age tells how old OHLC/activity is. Forming OI is unavailable. A just-started candle can be small without indicating inactivity or weakness.'),
 ],
 'Use Live to observe a reaction developing. Use the later Closed state to establish whether the defined close/confirmation actually occurred.'),
('Closed inspector: compare completed evidence',
 'Historical hover selects a candle for inspection. The continuous analyst still follows the latest market. Prior references exclude the inspected candle; gaps reset analytical warmup.',
 [
 ('Range; body; close location', 'The finalized versions of the live anatomy measures. A 70% body and close near the high describe a directional candle; these do not guarantee follow-through.'),
 ('Prior ATR: 14 bars', 'Mean prior true range: max(high-low, abs(high-prior close), abs(low-prior close)). ATR measures movement scale, not direction and not the probability of hitting a stop.'),
 ('Range / prior ATR', '0.5x: half that baseline; 1x: equal; 2x: double. These are descriptive comparisons. Bigger may mean expansion or chasing a stretched move; there is no universally best ratio.'),
 ('Return: bps', 'Log return from the preceding close. Positive/negative indicates the observed close-to-close change. Do not compare raw dollar moves across gold and BTC.'),
 ('Realized vol: 20 bars', 'Square root of the sum of squared log returns over the window, expressed in bps. This is a window movement measure, not annualized volatility or a forward price band.'),
 ('Efficiency: 20 bars', 'Absolute net close change / sum of absolute close-to-close changes, from 0 to 1. Near 0: little net progress despite movement. Near 1: a straighter observed path. Direction is read separately.'),
 ('Relative activity: 20 prior bars', 'Closed activity / mean of 20 prior closed bars. 1x equals baseline, 2x doubles it, 0.5x halves it. XM uses quote counts; Delta uses venue contracts. Compare like with like.'),
 ('Bar weighted-price proxy', 'Delta-only typical candle prices weighted by reported bar volume over 20 bars. It is a bar approximation, not a trade-by-trade VWAP. XM quote counts do not produce this proxy.'),
 ('Open interest and OI change', 'Delta provider units for outstanding positions; interval close minus open for change. Rising OI does not tell whether buyers or sellers will win: each contract has two sides.'),
 ('Available time and warmup', 'Available time records when the inputs could be used. The main context needs 20 contiguous prior bars. Many candles can exist while a gap still makes the analytical window unready.'),
 ],
 'A blank dash is a missing/unready measurement. It must not be read as zero or replaced by a more reassuring number.'),
('Context, horizons and visible venue activity',
 'Observation, Interpretation and Prediction have different meanings. The system keeps them separate so that a measured event does not become an invented forecast.',
 [
 ('Observation', 'Facts: candle movement, range, activity, spread, quote path and timestamps. Forming evidence is explicitly provisional. The update time tells whether the explanation is current.'),
 ('Interpretation', 'A rule-based description, such as developing upward movement, directional down, low efficiency, or a rejected range excursion. The closed directional rule uses efficiency at least 0.4 plus the sign of net movement; 0.4 is an experimental descriptive constant.'),
 ('Prediction / conditional scenarios', 'If a defined sequence completes, the engine shows a candidate path with trigger, stop, objective and invalidation. Edge unknown means no calibrated, out-of-sample success probability has been established. A conditional level is not a promised price move.'),
 ('Scalp, Intraday, Swing', 'Scalp watches 1m/5m; intraday 15m/1h; swing 4h/daily. Short-term buying can be a bounce inside longer-term selling. Conflicting states are information, not a command to combine votes.'),
 ('Watch next and reasons to pause', 'Tracks frozen range boundaries, persistence or failure after breaks, stretched moves, widened spreads, stale observations and insufficient history. An attention flag invites review; it is not proof of a trap.'),
 ('Top-five book imbalance', '(Displayed top-five bid size - ask size) / their sum, from -1 to +1. +0.6 means more displayed bid size in that snapshot. Orders can cancel, hidden liquidity is absent, and book imbalance is not buyer-aggressor volume.'),
 ('Trade tape', 'Recently received Delta trades with time, size and reported side where available. Coverage is partial/unsequenced. Captured footprint cells can inspect these receipts, with explicit unverified coverage. They are not a complete footprint or reliable cumulative delta. No XM trade tape is fabricated.'),
 ('Source comparison cards', 'Each source keeps its own prices, freshness and volume meaning. Agreement may be worth watching, but the system has not proved that one gold feed leads another or improves entry success.'),
 ],
 'Confirmed horizon cards change after their own closes. A daily card will naturally move less often than a one-minute live inspector; its timestamp and coverage explain the difference.'),
('Chart tools: turn visual analysis into explicit context',
 'The chart is a workspace, not an order terminal. All drawings are annotations; price-distance R:R is separate from account cash risk.',
 [
 ('Pan, zoom, Fit, Latest, Focus, Inspector', 'Drag to pan; wheel/pinch to zoom; drag price scale to resize. Fit shows loaded history. Latest returns to recent bars. Focus enlarges the workspace. Inspector hides/restores the side panel. Browser zoom and window width also affect space.'),
 ('Select, move, adjust, lock, delete', 'Use Cursor, click a line/body/border, drag the body to move it, and drag handles to adjust anchors. Lock prevents movement. Delete removes the selected drawing from view but preserves audit history. Settings opens only on request in a side panel.'),
 ('Level, Trend, Zone, Fib', 'Level is a price reference; Zone a bounded context area; Trend a manual line. Fib projects your chosen anchor geometry. A Fib ratio does not establish a target probability.'),
 ('A-B MTL leg', 'Draw the time leg. It scans enabled, available frames for the client script FVG/C1/C2 rules and selects the highest available enabled winners per direction/group. Missing higher-frame history can change what is eligible; no candles are invented.'),
 ('Current chart FVG / origin zones', 'A separate layer from A-B analysis, based on available chart-period candles. An origin-candle zone is an explicitly labelled OB proxy, not a verified rule for institutional orders. Visibility/lifecycle filters and local hidden zones can make a checked layer display no boxes.'),
 ('EMAs and previous-day extremes', 'Custom EMA periods/colours and prior UTC-day high/low provide context. EMA seeds from available contiguous history; loading older history can change its initial seed. UTC-day boundaries may differ from your broker session.'),
 ('Ruler / pips / ticks', 'Reports price distance, percentage, elapsed time and captured bars. A pip size is configurable; $0.10 is a display convention, not every broker gold-pip definition. Tick size comes from available product specifications.'),
 ('Long / Short manual R:R plan', 'Click entry to place a manual plan, then adjust entry, stop and target handles or exact Settings values. Stop/target placement defaults are aids, not recommendations. R:R here excludes position size, fees, financing and slippage.'),
 ('Activity and older candles', 'Open Display to toggle activity, OI or estimated candle pressure. Hover shows numeric activity. Scroll left, Older candles and Go to UTC request paged history; a browser window holds at most 10,000 bars. You can continue to earlier windows. Provider coverage limits availability. Calendar chart summaries label partial inputs; confirmed analysis remains strict.'),
 ],
 'The highest timeframe found in a selected leg is conditional on enabled frames, history coverage and the exact script rules. FVG, C1/C2 and OB proxy labels alone do not establish an entry edge.'),
('Independent Entry assistant: what to wait for',
 'Independent watches currently run on XM demo gold and Delta BTC, without a client thesis. PAXG remains separate market context with legacy paper experiments. Continuous scanning means continuous assessment, not a trade opportunity on every candle.',
 [
 ('Scanning', 'No qualifying experimental sequence yet. Waiting is an intentional output; the engine does not invent a signal to fill the panel.'),
 ('Developing / waiting for confirmation', 'A measured starting condition exists, but its later retest, reclaim or follow-through has not completed. A forming-price crossing can reverse before close and cannot create a confirmed paper entry.'),
 ('Range break + held retest', 'Close beyond the frozen prior range, later touch/retest and close holding beyond it, then a subsequent close beyond the retest extreme. The objective projects the original range width. This does not prove a breakout will continue.'),
 ('Failed break + reclaim', 'Excursion through a prior range edge, directional close back inside, then a later close through that candle extreme. The opposite original range edge is the objective. This is a defined rejection experiment, not verified stop hunting.'),
 ('Directional pullback', 'Prior efficient directional movement, a counter-direction candle, then later close through its opposite extreme. The prior directional range edge is the objective. A pullback may still become a reversal.'),
 ('Candidate / blocked / cancelled', 'Confirmation is only one gate. Fresh matching-market quote, entry band, spread, risk geometry, cost scenario and minimum net R:R must pass. Late/chased entry, missing costs, structural invalidation or bad continuity can block/cancel it.'),
 ('Live risk preview', 'Long uses Ask, short uses Bid. Review stop distance and nearby objective. The default entry band extends only 0.35 frozen ATR beyond confirmation; quotes outside it are rejected. A live preview is not a broker order.'),
 ('Conditionally qualified / paper active', 'Paper recording requires owner-enabled capture and declared costs. It records simulated observed-quote paths only. No trade is sent to MT5 or Delta. No account drawdown, lot sizing or funded-firm compliance is enforced.'),
 ],
 'Use Show conditional levels to see the exact experiment on its matching chart. Judge the written trigger and invalidation, not a colour or a label suggesting confidence.'),
('Client levels, costs and the paper journal',
 'Your manual analysis and the independent engine are separate. Entering a thesis tells the system what extra level-specific question you want monitored.',
 [
 ('Create a thesis', 'Select a Level or Zone and Use for entry, or add a thesis. Provide direction, type/horizon, zone, target, hard invalidation, confirmation timeframe, expiry, minimum R:R and an explicit additional cost allowance.'),
 ('The thesis entry test', 'Zone contact, then a directional closed reclaim, then a later close through the reclaim extreme. Fresh quote/cost/chase checks happen afterwards. The system tests your proposed reaction; it does not certify that your directional thesis is correct.'),
 ('Manual R:R versus scenario net R:R', 'Manual drawing R:R = reward distance / risk distance. Engine scenario net R:R = (reward - additional cost) / (risk + additional cost). It uses entry/exit quote sides; additional allowance must not count spread again.'),
 ('Hypothetical cost example', 'Risk $2, reward $4, additional round-trip allowance $0.20 gives net R:R 3.8 / 2.2 = 1.73, not 2.00. These are illustrative price distances, not a broker quote or recommended trade.'),
 ('Unknown costs', 'Blank costs block qualification. Explicit zero means a declared zero-additional-cost experiment, not proof trading is free. Fees, slippage and financing depend on account and holding period.'),
 ('Entry timing gates', 'Independent entries require quote market/receipt ages from 0 to 5s, quote after confirmation, spread at most 10% of risk distance, at least three ticks of risk, valid grid and minimum scenario R:R (default 1.5). These are experimental gates, not proven optimal settings.'),
 ('History and terminal states', 'Expired, invalidated, cancelled, blocked and completed records remain in history rather than active plans. Read why the plan ended. An expired entry without a fill is neither a profitable trade nor a loss.'),
 ('Unknown paths and statistics', 'A restart, unusable clock or observed gap longer than 15s can suspend paths. Missed barriers are not reconstructed as wins. Resolved mean net R is descriptive; small overlapping samples, missing outcomes and sampled quotes do not validate a signal.'),
 ],
 'Before a real order, verify your actual account price, contract, stop rules, costs, cash risk and funded-firm limits in your own execution environment. This pilot does not calculate or enforce them.'),
('Worked reading examples: numbers are evidence, not commands',
 'All prices and values on this page are hypothetical. They demonstrate how to reason across measurements, not a live recommendation or calibrated success forecast.',
 [
 ('A gold level reacts, but entry is not confirmed', 'Your long zone is $4,120-$4,122. A forming candle dips below it then returns inside, with a long lower wick. Observation: excursion/recovery so far. Interpretation: developing rejection. Missing evidence: completed reclaim and later follow-through. The independent assistant may have no setup; your thesis can watch this specific zone.'),
 ('A stronger candle still has execution friction', 'Closed range $3, prior ATR $2: 1.5x. Body 80%, close location 90%, activity 1.8x. This describes expansion and above-baseline activity. If the available stop is $1 away and spread $0.20, spread is 20% of risk: the independent 10% gate blocks admission even with an impressive candle.'),
 ('A wick is not proof of a trap', 'High crosses the prior high but close returns below. Observation: upper range rejection. Interpretation: failure to hold the excursion on this bar. It does not reveal hidden stops or institutional intent. Later price may break again or continue lower; use the defined next-close condition.'),
 ('A rising market can be a choppy path', 'Net 20-bar movement is positive but efficiency 0.12. Price ended higher while repeatedly reversing. A directional entry may face repeated pullbacks. This is evidence of low path efficiency, not a measured probability that the next trade loses.'),
 ('Early activity is easy to misread', 'One-minute candle is 10 seconds old and forming tick count is 0.30x the full-bar average. It has had one-sixth of a full minute. Do not label it weak using a final-bar benchmark. The pilot has not calculated a seasonally/time-normalized expected activity path.'),
 ('Cross-feed disagreement', 'XM rises while Delta PAXG is flat and its quote is stale. The stale Delta quote is excluded from live confirmation. Even if both are fresh, they are different instruments and venues; a price difference alone is not an actionable arbitrage or a gold forecast.'),
 ],
 'A useful assistant can tell you what is missing, why waiting is justified and when a planned entry is too late. That is valuable even before any statistically reliable predictive edge exists.'),
('Number reference: what is good, and what is only a rule?',
 'There is no validated combination of best numbers for a perfect trade in this release. The comparisons below help interpretation; implemented thresholds are stated so you can understand why a label or block appeared.',
 [
 ('Activity 0.5x / 1x / 2x', 'Half / equal / double the prior same-source full-bar mean. Higher is more activity, not automatically buying. Do not compare a forming partial interval to a final interval without noting progress.'),
 ('Efficiency 0 / 0.4 / 1', 'No net progress / the current descriptive direction threshold / a straight observed close path. The 0.4 rule is not an empirically optimal entry threshold.'),
 ('Range 1.5x ATR + body 70%', 'Current expansion flag rule. Both must pass after sufficient closed warmup. More expansion can also mean less remaining room before an objective.'),
 ('Close location 10% / 50% / 90%', 'Near low / mid-range / near high on that candle. Not a forecast percentile or win rate.'),
 ('Spread 2x recent median', 'Continuous analyst attention flag after enough sampled quote history. Also flags spread at least 10% of ATR. Independent entry separately compares spread with stop risk, not ATR.'),
 ('Net R:R at least 1.5', 'Default experimental engine admission threshold after the declared allowance, not a profitability guarantee. Win/loss frequencies, slippage, gaps and costs determine eventual expectancy.'),
 ('Book imbalance +0.6 / -0.6', 'More displayed top-five bids / asks in this venue snapshot. There is no validated buy/sell cut-off. Displayed orders may vanish before price reaches them.'),
 ('Dashes, Warming up, Stale, Unknown', 'Respect these outputs. Missing evidence is not neutral or bullish evidence. A blocked setup is not made reliable by lowering a gate.'),
 ],
 'Prefer explicit invalidation, adequate remaining reward after costs and fresh source-matched evidence. Any claim of a high-probability model must come later from chronological, out-of-sample and forward testing.'),
('Availability, troubleshooting and research integrity',
 'The pilot runs on the owner computer with MT5 connected. Sleeping, shutdown or lost connectivity interrupts access and collection. History downloads cannot recover every missed quote or hypothetical fill.',
 [
 ('Activity bars', 'Delta total activity is venue contracts; XM activity counts broker ticks. Pressure mode shows estimated buy/sell portions. Captured Delta mode shows received aggressive buy/sell trades with unverified coverage. Ordinary total-bar colour follows candle direction. Toggle the pane off when not needed.'),
 ('Footprint / CVD / Volume bubbles', 'True footprints and CVD need a complete aggressor-classified trade stream; the current XM feed cannot supply it and Delta tape coverage is unverified. Candle activity bubbles are available: size reflects reported candle activity, colour follows candle direction. They are not individual trades or aggressor bubbles.'),
 ('DOM / Liquidity heatmap / Flow mode', 'Delta current displayed depth can be read where fresh. A reliable historical heatmap needs validated retained depth updates and clear cancellation/lifecycle handling. No global gold DOM, hidden liquidity or verified XM depth is displayed. Flow Mode has no validated standalone definition here.'),
 ('Fixed / anchored profiles', 'Available as explicit estimates: each loaded closed bar activity is allocated uniformly across its high-low range. XM profiles show broker tick activity. Exact executed-volume-at-price requires a complete trade tape; these bar estimates do not supply it.'),
 ('AI news intelligence', 'Not connected. The pilot does not manufacture news or causal explanations. Later additions need licensed timestamped sources and separation of facts, summaries and tested market effects.'),
 ('Blank BTC / flat activity / wide screen', 'Switching markets should reset the price and activity scales. Fit or Latest re-scales the chart. Numeric hover is the first check for apparent flatness. The workspace is made fluid for ultrawide screens; use Focus and hide Inspector for more chart area. If blank persists, report the instrument, timeframe, freshness and browser.'),
 ('Missing higher-frame candles', 'Older candles requests only supported available history. Confirmed derived analysis requires complete inputs; calendar chart summaries now display and label partial periods. Unverified broker session gaps can prevent confirmed warmup even when historical candles are visible. Do not invent flat bars to fill them.'),
 ('Provenance and trust', 'Source, market time, receipt time, available time, candle completeness, revisions and feature/rule versions are retained. Broker session/UTC mapping is estimated and labelled. Counts of captured revisions demonstrate recording, not predictive accuracy.'),
 ],
 'Source references checked 6 October 2026: MetaQuotes bar fields and available history (www.mql5.com/en/docs/python_metatrader5/mt5copyratesfrompos_py); MetaQuotes tick volume definition (www.mql5.com/en/docs/series/itickvolume); Delta API (docs.delta.exchange). All strategy constants and UI definitions are from the current Observatory implementation. No passwords, private URLs or account details are included.'),
]

PAGES.append(('Chart workspace: tools without clutter',
 'Use the slim drawing rail and Display menu. The inspector and drawing properties are optional side panels. Use + Charts for one, two, three or four simultaneous panes. Each has an independent market, interval, scale and live subscription. Main chart controls the drawings and inspector; Make main swaps a companion into that role.',
 [
 ('Lines, notes and paths', 'Horizontal/vertical lines, trend, arrow, parallel channel, regression, text and price note are available. Curve uses start, control and end points. Path uses multiple clicks; Enter finishes it. Click a drawing to select, drag to move, and drag handles to reshape.'),
 ('Settings and visibility', 'Double-click a drawing to edit text, colour, font, line style/width or profile bins. Delete archives it. Individual hide/lock is saved; the drawing list restores hidden objects. Global hide/lock affects this browser. Weak magnet snaps nearby OHLC within 12 pixels; strong magnet selects the closest OHLC.'),
 ('90% body candles', 'Exact supplied rule: abs(close-open) / (high-low) at least 0.90, with non-zero range. Closed bullish candles get a green 90% below; bearish candles get red above. Geometry describes the candle, not win probability or an entry command.'),
 ('Volume-width candles / bubbles', 'Optional width and bubble radius use square-root activity relative to the visible window mean, with clipping. On XM this is tick activity; Delta uses reported contracts. Colours follow candle direction. These are visual conventions, not actual buy/sell quantities.'),
 ('Estimated pressure split', 'Up estimate = activity x (close-low)/(high-low); down is the remainder. Zero-range candles split equally. Paired green/red positive columns sum to activity. Hover shows both estimates, total and a 20-bar average when all 20 observations exist. A high close does not prove executed buying: this is explicitly an estimate.'),
 ('Profiles and regression', 'Fixed/anchored profiles allocate loaded closed-bar activity across price bins and highlight the largest estimated bin. Regression fits closed-price observations with +/-2 residual standard deviations. Neither is a validated forecast or exact executed-volume distribution.'),
 ('Price alerts', 'Pick bid, ask or midpoint and upward/downward/either crossing. Fresh observed quotes after alert creation trigger once; gaps/restarts reset the baseline. Alerts are persisted, not orders. The server/collector must run, and visual delivery needs a signed-in open browser.'),
 ('History and intervals', 'The menu groups received-trade ticks, seconds, common minutes/hours and calendar intervals. Seconds/ticks are Delta captured-trade views only; available history begins with collection. Native minute/higher candles load paged history; higher intervals request history automatically. PAXG starts February 2026; its only yearly candle is developing. Calendar summaries label partial coverage. Analysis below uses confirmed 1m candles for captured-trade chart views.'),
 ],
 'Keep source identity visible in your reasoning. A clearer chart helps implement your analysis; it does not create a perfect entry or demonstrate a statistical edge. Read the separate CHART_WORKBENCH.md for formulas and availability details.'))

PAGES.append(('Captured trade flow: read the evidence correctly',
 'Delta venue activity can show more than candle colour. The new display measures received trades, while retaining the limits of an unsequenced public stream.',
 [
 ('Choose the right mode', 'Display > Activity bars: Pressure estimate splits provider bar activity by close location. Captured aggressive buy/sell uses websocket receipts and the provider-reported buyer role. These are different calculations; neither is global gold volume.'),
 ('Green, red and unknown', 'Captured buy is aggressive-buy contracts; sell is aggressive-sell contracts. Every execution has a buyer and seller: side describes which one initiated it. Unknown side remains a separate quantity. Missing receipts are not silently supplied by the full candle volume.'),
 ('Numbers and average', 'Hover a candle or its activity pane to read both sides and the total. SMA 20 needs 20 available observations. No observation is not zero. A large buy total alone does not establish that price must rise.'),
 ('Footprint cells', 'Display > Chart style > Captured Delta footprint. Zoom in. Left red cells show aggressive sell, right green show aggressive buy at grouped price bins. Delta above a bar is captured buy minus sell. Screen zoom may merge adjacent bins, preserving their captured quantities.'),
 ('Coverage and gaps', 'Coverage stays UNVERIFIED. Restart/disconnection boundaries are recorded. The first bucket can be partial. Hourly/daily footprints aggregate all saved receipts in each selected interval; smaller views have a 50,000-receipt budget. No trade capture means no captured split, not zero trading. Identical unsequenced deliveries remain ambiguous.'),
 ('Seconds and trade ticks', 'Seconds group receipts by event time and do not invent empty bars. N-tick charts group N received trades in persistent receipt order, not quote ticks. Tied/backward event times get a minimally adjusted chart axis; original timestamps remain stored. These views never replace native research features.'),
 ('How alerts work', 'Alerts test a fresh bid, ask or midpoint crossing once, after establishing a baseline. Gaps/restarts reset it. The server must run. The browser shows a notice; enable sound and grant desktop notification permission separately. Telegram needs a paired private recipient. Owner alerts stay private; client alerts can also copy the owner.'),
 ],
 'These tools help inspect participation around a level, rejection or continuation. They cannot certify absorption, institutional intent, perfect entries or a success probability. Validate any entry rule against complete-enough data and realistic costs before relying on it.'))

PAGES.append(('How far back can you browse?',
 'History availability differs by market and data type. These checks were made on 6 October 2026; slot estimates describe elapsed time, not an audited count of every available candle.',
 [
 ('Verified price starts', 'Delta PAXG native history begins 19 February 2026; BTC begins 29 December 2023. Minute starts were verified at 13:54 and 13:26 UTC respectively. There can be gaps and provider retention differences.'),
 ('Minute ceilings', 'PAXG / BTC: approximately 330,000 / 1.46 million one-minute slots; 66,000 / 291,000 five-minute slots; 22,000 / 97,000 fifteen-minute slots. These are ceilings before missing intervals, not already downloaded totals.'),
 ('Hours and days', 'PAXG / BTC: about 5,496 / 24,288 hourly slots and 1,374 / 6,072 four-hour slots. The actual daily API sample returned 230 / 1,013 rows including the current day.'),
 ('Monthly and yearly views', 'PAXG spans 9 months and only 2026: no completed calendar year exists yet. BTC spans 35 months and four calendar years including partial 2023 and developing 2026. Partial calendar summaries are labelled; research confirmation stays strict.'),
 ('Browser working window', 'Each pane keeps at most 10,000 price bars in memory. Scroll left or Older candles pages earlier; Go to UTC jumps directly to a period. A full window switches to an older window. Latest restores current candles. The disk archive is retained.'),
 ('Footprint, seconds, ticks', 'Dedicated receipt collection began on 6 October in this installation. Older OHLC volume cannot reconstruct individual trades. These displays extend only through stored receipts, with gaps disclosed. Footprint zoom-out keeps price candles visible.'),
 ('Chart layout', 'Drag column and row dividers to resize panes. Double-click a divider to restore equal sizes. Full view on any chart maximizes it; Restore or Escape returns to the saved layout. Small screens stack charts vertically.'),
 ('XM and reference data', 'XM history depends on the connected terminal, broker retention and Max. bars in chart setting. Tick activity is not executed gold volume. Tiingo reads its own archive and request budget; one feed does not backfill another.'),
 ],
 'Delta serves at most 2,000 native candles per response; browsing uses rate-limited pages. See HISTORY_COVERAGE.md for exact verified start times and estimates. No synthetic candles or buy/sell trades are created to fill gaps.'))

PAGES.append(('Live updates, footprints and outage recovery',
 'A measurement can update every few seconds while its confirmed interpretation stays unchanged. Read the timestamp and named data source before judging a panel.',
 [
 ('Live analyst and Watch next', 'The selected forming candle, current range, activity and sampled quote movement drive developing observations. Watch next names a continuation test and a failure test around the measured range. It is a conditional scenario, not a promised future move.'),
 ('Observation / Interpretation', 'Observation contains measured facts. Interpretation applies declared rules to those facts. A completed-bar state only changes after another admitted close or correction. Repeated wording can be correct if the market has not met a new condition; fresh numerical evidence should still change.'),
 ('Scalp / intraday / swing', '1m/5m, 15m/1h and 4h/daily cards retain their confirmed state and show provisional change from open, range and time to close when fresh measurements exist. Warming up reports the available contiguous prior bars. Stale and unavailable are not trading opinions.'),
 ('Prediction: edge unknown', 'Conditional levels can be estimated from structure, but there is no validated probability model. Edge unknown is an honest model status, not a frozen price forecast. A profitable-looking paper example cannot establish a reliable win rate.'),
 ('Partial or missing footprint', 'Cells are captured sell x buy at grouped price bins. A half-filled price range can mean we missed earlier trades or started mid-candle. Plain candles marked No trade capture retain price history only. Zoom in for readable cells; higher frames contain only the receipts actually saved.'),
 ('Heatmap and history', 'The heatmap shows sampled resting Delta orders, not executed trades. Stronger intensity means larger displayed size at that venue; orders can cancel. Its browser-session history cannot be recreated from past candles. Candle downloads provide OHLC and total volume only, now used directly for local history paging.'),
 ('Sleep / Wi-Fi outage', 'The demo is unavailable while the owner laptop sleeps or loses connectivity. The supervisor detects an expired or persistently unreachable tunnel and retries, but a Quick Tunnel may get a new URL. New starts need archive replay; missed paper paths stay unknown. A domain keeps the address stable, not the laptop online.'),
 ],
 'Use timestamps, measured values and the reason for waiting to assess current evidence. The assistant can be useful without changing its opinion on every quote.'))

PAGES.append(('Entry engines and an honest backtest',
 'There are three separate assistants. Do not combine their results or treat an OHLC diagnostic as an exact replay of live paper execution.',
 [
 ('Independent entry engine', 'Currently XM demo gold and Delta BTC only. It watches range break plus held retest, failed break plus reclaim, and directional pullback. It requires 20 contiguous prior bars, later closed confirmation, known tick size, fresh same-market quotes, acceptable spread, no chase, and declared cost/R:R checks. No client drawing is required.'),
 ('Higher timeframe capability', 'Independent watches run on 1m, 5m, 15m, 1h, 4h and daily. A daily setup needs daily confirmations, not a one-minute shortcut. Missing native history or broker session gaps can keep swing watches warming up. A supported frame is not proof of a tested swing edge.'),
 ('Independent paper capture', 'Off until enabled with an explicit additional round-trip cost allowance. Default minimum scenario net R:R is 1.5. Long uses ask entry / bid exit; short uses bid entry / ask exit. Stop, target or expiry resolve on observed usable quotes. A gap over 15 seconds or restart suspends the path without inventing an outcome.'),
 ('PAXG legacy paper', 'PAXG has separate range-rejection / range-breakout paper hypotheses, not the independent three-family engine. It requires current complete candles and post-decision quotes, uses a roughly 2R structural plan and labels outcomes experimental. Legacy gross R is not independent cost-adjusted R. Tiingo legacy context is separate too.'),
 ('Client levels', 'Your direction, zone, target and invalidation add extra monitoring: contact, closed reclaim, then later closed follow-through. Its current confirmation frames are 1m/5m/15m/1h. Selecting a swing label does not add 4h/daily confirmation. Levels left only on TradingView are invisible to Observatory.'),
 ('What is testable now', 'Downloaded OHLC and total venue volume can support historical candle-rule diagnostics. Existing evaluate tests the legacy rules and a momentum baseline using final candle revisions, two-bar entry delay, separate chronological partitions, assumed costs and stop-first ambiguity. It does not replay the independent live engine or validate its edge.'),
 ('Backtest the exact engine', 'Freeze rule/version, market, timeframe and costs first. Use only inputs known at each historical decision, preserve gaps and waiting states, model bid/ask fills and overlapping positions, separate chronological training/validation/test windows, compare baselines and report unresolved paths. Older missing quotes/footprints need disclosed assumptions; then confirm results prospectively.'),
 ],
 'There is no validated perfect entry or universal best number. Review the named trigger, invalidation, remaining reward after costs, data freshness and explicit reason for waiting.'))

def build():
    OUT.parent.mkdir(parents=True,exist_ok=True)
    navy=colors.HexColor('#142b37');gold=colors.HexColor('#9b762b');muted=colors.HexColor('#526470')
    body=ParagraphStyle('Body',fontName='Helvetica',fontSize=10,leading=14,textColor=navy,spaceAfter=8)
    small=ParagraphStyle('Small',parent=body,fontSize=9,leading=12)
    title=ParagraphStyle('Title',parent=body,fontName='Helvetica-Bold',fontSize=23,leading=28,spaceAfter=12)
    intro=ParagraphStyle('Intro',parent=body,fontSize=11,leading=16,spaceAfter=14)
    term=ParagraphStyle('Term',parent=small,fontName='Helvetica-Bold')
    def p(text,style=body):return Paragraph(escape(text),style)
    flow=[];md=['# Gold Observatory - Client field guide','', 'Pilot update | Reviewed 7 October 2026','']
    for index,(heading,opening,rows,note) in enumerate(PAGES):
        if index:flow.append(PageBreak())
        flow.extend([p(f'{index+1:02d} / CLIENT FIELD GUIDE',ParagraphStyle('Kicker',parent=small,textColor=gold,fontName='Helvetica-Bold',spaceAfter=7)),p(heading,title),p(opening,intro)])
        table=Table([[p(a,term),p(b,small)] for a,b in rows],colWidths=[135,360],hAlign='LEFT')
        table.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('ROWBACKGROUNDS',(0,0),(-1,-1),[colors.HexColor('#f0f4f5'),colors.white]),('LINEBELOW',(0,0),(-1,-1),.3,colors.HexColor('#d4dfe3'))]))
        flow.extend([table,Spacer(1,12),p(note,small)])
        md.extend(['## '+heading,'',opening,''])
        for a,b in rows:md.extend(['### '+a,'',b,''])
        md.extend([note,''])
    def chrome(canvas,doc):
        w,h=A4;canvas.setStrokeColor(gold);canvas.setLineWidth(1);canvas.line(50,h-38,w-50,h-38)
        canvas.setFont('Helvetica-Bold',8);canvas.setFillColor(navy);canvas.drawString(50,h-28,'GOLD OBSERVATORY')
        canvas.setFont('Helvetica',8);canvas.setFillColor(muted);canvas.drawRightString(w-50,h-28,'CLIENT FIELD GUIDE | 7 OCT 2026')
        canvas.drawString(50,29,'Experimental assistance | No orders | No validated win probability')
        canvas.drawRightString(w-50,29,str(doc.page))
    doc=SimpleDocTemplate(str(OUT),pagesize=A4,leftMargin=50,rightMargin=50,topMargin=59,bottomMargin=52,title='Gold Observatory - Client field guide',author='Gold Observatory')
    doc.build(flow,onFirstPage=chrome,onLaterPages=chrome)
    (ROOT/'docs/TRADER_GUIDE.md').write_text('\n'.join(md),encoding='utf-8')
    reader=PdfReader(OUT)
    text='\n'.join(page.extract_text() for page in reader.pages)
    normalized=' '.join(text.split())
    assert all(heading in normalized for heading,_,_,_ in PAGES)
    assert len(reader.pages)==len(PAGES),f'Unexpected overflow: {len(reader.pages)} pages'
    print(f'Created {OUT}; {len(reader.pages)} pages; all sections extracted.')

if __name__=='__main__':build()
