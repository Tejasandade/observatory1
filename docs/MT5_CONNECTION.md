# Actual execution feed and 24/7 deployment

**0.11 update:** A separately pinned local XM **demo** collector is now connected.
See [demo behavior and clock limitations](XM_DEMO_FEED.md). The investor-access
probe and hosted/client-account plan below remain separate; no actual client
account or secure cloud bridge has been connected.

Recommended end state: one privately hosted Observatory web application, with
authenticated access, and an MT5 read-only collector on a Windows VPS beside a
dedicated desktop terminal. The app can run on Linux; the Python/MT5 integration
attaches to a desktop terminal on its collector host. These may be one Windows
VPS for an initial deployment, then separate when operational needs justify it.
Running separate complete copies on every user's PC fragments data and research
history and stops capture when those PCs sleep. Keep clients as browser sessions.

The present release remains a local loopback application. It has **no web-user
authentication, hosted tenant isolation or authenticated remote MT5 bridge**.
Do not expose port 8765 publicly. A hosting step must add TLS/login/session and
authorization controls, authenticated encrypted collector ingress, unique source
identities, heartbeat/gap handling, supervised processes, retention/backup/restore
and health alerting. Funding-program risk limits should be versioned profiles;
they must not be assumed to follow a broker name. Switching firm or trading
personal capital then changes the account profile, not the whole architecture.

## Does the client need to share the account?

We need access to the exact execution **market-data feed**, not trading authority.
MT5 account authorization uses account number, password and exact server. An
investor password allows viewing account status and analyzing prices but does
not grant trading. It is still a private credential and may reveal account
information to anyone using it. See [official MT5 authorization](https://www.metatrader5.com/en/terminal/help/startworking/authorization).

Preferred: the client logs a dedicated collector terminal in with investor access
locally on the client-controlled Windows PC/VPS. Credentials remain in MT5;
the collector exports only allowlisted market data. The web app neither asks for
nor receives the trading/master password. If investor access is unavailable,
read-only code beside a normally logged-in terminal avoids trading calls, but
does not remove that terminal's trading capability. Do not claim it provides
the same broker-enforced permission boundary.

XM and SharkFunded should not be treated as an automatically identical feed.
Use the server shown by the account actually used to place the trade and its
exact gold symbol suffix. A demo account or another broker's feed is useful for
development, but is not verified execution-feed parity. Source permissions and
any firm-specific restrictions need confirmation before connecting/sharing data.

## Client setup and diagnostic

1. Choose an always-on Windows PC/VPS for the collector. Install the actual
   broker's MT5 desktop terminal and log in locally using dedicated investor
   credentials. No passwords should be sent in chat or command-line arguments.
2. Record the exact server and gold symbol from that terminal (e.g. its actual
   GOLD / XAUUSD suffix). Add the symbol to Market Watch and open an M1 chart.
3. In a Python environment on that Windows collector, install the optional
   official `MetaTrader5` package. It is not a core Observatory dependency.
4. Run the connection probe from this repository, substituting actual paths:

   ```powershell
   python scripts/mt5_readonly_probe.py --terminal "C:\Broker MT5\terminal64.exe" --server "EXACT-SERVER" --symbol "EXACT-GOLD-SYMBOL"
   ```

   It prompts for the expected account number locally to prevent accidentally
   attaching to another account. It refuses a server/account mismatch or reported
   trading permission. Account number, balance, positions, orders and passwords
   are not exported. `initialize(path)` can start the specified terminal, so run
   it only on the intended collector host. [Official initialization API](https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py).
5. Review the quote timestamp/spread, exact symbol, chart mode, tick size, contract
   size, quantity steps and stop restrictions. Verify investor authorization
   explicitly in MT5; `trade_allowed=False` alone cannot prove its login type.
   [Official symbol properties](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfo_py).
6. The probe's redacted result is the input for implementing/verifying the broker
   session adapter and secure collector ingestion. **It is not a connected feed
   or a remote cloud bridge.** No real account was available for integration tests.

## Normalization that must be verified before entries

Read broker bid/ask and tick timestamps for spread/execution geometry. Tick last
price/real volume can be unavailable for OTC gold CFDs; don't substitute a venue
trade price or manufacture order flow. Preserve tick-volume counts as labeled
quote-activity proxies, distinct from traded exchange volume and open interest.
Bar index zero is the current bar; historical availability is limited by terminal
history. [Official tick API](https://www.mql5.com/en/docs/python_metatrader5/mt5symbolinfotick_py),
[official bars API](https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesfrompos_py).

Broker daily/4H session boundaries and DST can differ from our fixed UTC bars.
Preserve source boundaries and chart price basis. Do not force broker bars into
the existing aligned UTC candle schema. Store market/source/server/symbol/feed
identity explicitly and verify both close parity and clock correctness. Optional
UTC research aggregations should be a separately versioned view of admitted ticks.
Never silently switch execution feed to another source when disconnected.

Before cash position sizing, verify contract specifications, account currency,
lot steps, stops, fees, slippage/financing and the exact funded-program limits.
Market-only access cannot automatically know current daily loss headroom or
existing exposure; that requires a separately authorized minimal account-data
reader or an explicit manually maintained risk profile.
