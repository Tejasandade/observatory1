# Price alerts, Telegram and reading sampled depth — 0.21

## Reading the heatmap

For India time, open **Display → Time zone & clock** and choose **India · IST (UTC+05:30)**. Choose **12-hour · AM/PM** independently. The settings apply to every chart window, axes, crosshair, inspector and displayed timestamps, and are remembered in this browser. Midnight and dates adjust automatically. Stored timestamps, candle boundaries and date-entry fields explicitly labelled UTC remain UTC.

The heatmap records **displayed resting orders at Delta India**, not completed trades, global gold liquidity or XM execution depth. Green cells are displayed bids, red cells are asks. Brightness compares order size on a logarithmic scale with the sampled session's larger sizes; it is not a probability. The top-15 feed only covers the nearest fifteen displayed levels on each side.

Read the inset from left to right: time in the selected display zone advances horizontally; prices run vertically on the inset's own scale. A bright band that stays at the same price means that larger displayed orders remained visible at that level across those samples. If it fades or disappears, the orders could have traded, cancelled or moved. The heatmap alone cannot distinguish those outcomes. A staircase that follows the market mainly shows the nearby book moving as price moves, not a forecast.

For example, if price approaches a persistent bright bid band, watch whether those bids remain, how aggressive Delta sell/buy receipts behave, and whether price actually holds or reclaims the level. If the band vanishes, do not assume support remains. Use price response, costs and a clear invalidation together; there is no universally best heatmap number or guaranteed entry.

The main chart puts samples at their actual time and price. The inset uses its own scale to remain readable on hourly charts and displays at most the last ten minutes of session samples. Collection begins when enabled and resets on page reload. Candle history contains OHLC/volume, not earlier resting orders, so it cannot fill old heatmap areas. Future complete historical depth would require a separate continuously recorded book archive; the present overlay does not have that archive. Gaps remain blank, samples stop after at most five seconds, and stale depth is marked. Blank areas do not prove there were no orders.

## Creating a real price alert

Open **Alerts**, enter a price/name, choose Bid, Ask or Midpoint and Upward, Downward or Either. Press **Create alert**. Drawing a level alone does not arm an alert. The alert list shows the chosen quote side, its latest watched value and whether it has a fresh baseline.

The first fresh quote after creation establishes the starting side; a later crossing triggers once. An upward alert at 4,160 needs an observed chosen quote below 4,160 followed by one at or above 4,160. If it is already above when armed, it does not trigger immediately. A bid watch can differ from the chart's last-trade price or candle wick. Delta's displayed book supplies its bid/ask; XM supplies the broker CFD quote. No historical crossing is invented. After a restart or a gap over fifteen seconds, the next quote establishes a new baseline. Create another alert after a one-shot trigger if needed.

## How notifications arrive

- **On-screen:** triggered alerts appear as dismissible notices while this page is running. Recent unseen triggers from the last ten minutes are also shown after loading; the list retains older results.
- **Sound:** click **Enable sound** in Alerts to unlock browser audio. This must be done again on a newly loaded page. Browser/OS mute settings still apply.
- **Desktop:** click **Enable desktop notifications** and grant browser permission. This implementation requires the page to remain open; it is not background web push. Browser/OS notification settings apply.
- **Telegram:** runs on the server and works with the browser closed while the laptop/server is awake, online and collecting fresh data. Your approved owner private chat is linked. Client chats are not linked yet. The client must later open an owner-issued pairing link or have an explicitly approved destination configured.

**Test browser alert** tests the local notice/notification controls and does not create a market watch. The Telegram connection test is separately marked as a test.

## Account privacy and delivery status

Each new alert records its creator from the signed-in account. Owner alerts go only to owner-approved destinations. A client's alert goes to that client's configured chat plus the owner's destinations. Another client's destinations are excluded. Clients cannot read or cancel owner alerts. Existing unattributed legacy alerts are conservatively treated as owner alerts.

Telegram records queued, sending, delivered, retry, failed or uncertain delivery for each alert and destination. A Telegram API acceptance is not proof the person read it. Explicit rate-limit/rejection responses may retry a bounded number of times; ambiguous timeouts and interrupted sends are marked uncertain rather than blindly sending duplicates. Tokens and chat IDs are stored privately and are never returned to the browser. Do not use Telegram commands to place trades; this bot only sends notifications.

API reference: [Telegram sendMessage and getUpdates](https://core.telegram.org/bots/api), [private-chat deep-link pairing](https://core.telegram.org/bots/features#deep-linking).
