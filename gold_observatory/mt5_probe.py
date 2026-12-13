"""Optional local MT5 market-data probe. No trading or account-data export.

This is a connection diagnostic, not an installed cloud bridge or broker feed.
Account/server verification happens locally; account details are not emitted.
"""
import math
import time

SPEC_FIELDS = ('name', 'digits', 'point', 'trade_tick_size', 'trade_contract_size',
               'trade_tick_value_profit', 'trade_tick_value_loss', 'currency_profit',
               'volume_min', 'volume_max', 'volume_step', 'trade_stops_level',
               'trade_freeze_level', 'chart_mode')


def probe(api, terminal_path, expected_server, symbol, expected_login):
    """Explicit terminal/account pinning. Secrets remain in the MT5 terminal."""
    if not api.initialize(terminal_path, timeout=10000):
        raise ValueError('Cannot attach to the selected MT5 terminal. Open it and log in locally.')
    try:
        terminal, account = api.terminal_info(), api.account_info()
        if not terminal or not terminal.connected or not account:
            raise ValueError('Terminal is not connected to an account.')
        if account.server != expected_server or account.login != expected_login:
            raise ValueError('Terminal account/server differs from the configured feed. No data exported.')
        if account.trade_allowed:
            raise ValueError('Account reports trading permission. Use a dedicated investor-login terminal for this probe.')
        spec = api.symbol_info(symbol)
        if not spec or not spec.visible:
            raise ValueError('Exact symbol is not visible. Add it to Market Watch in MT5 first.')
        tick = api.symbol_info_tick(symbol)
        if not tick or not (0 < tick.bid <= tick.ask and all(math.isfinite(x) for x in (tick.bid, tick.ask))):
            raise ValueError('Valid bid/ask unavailable; check symbol and trading session.')
        # Bar zero is explicitly provisional. Broker session bars remain raw;
        # never force them into Observatory UTC bins without a session adapter.
        rates = api.copy_rates_from_pos(symbol, api.TIMEFRAME_M1, 0, 4)
        if rates is None or len(rates) == 0:
            raise ValueError('No M1 history; open the symbol chart and allow MT5 to load it.')
        received = time.time_ns() // 1000
        bars = [{k: int(row[k]) if k in ('time', 'tick_volume', 'spread', 'real_volume') else float(row[k])
                 for k in ('time', 'open', 'high', 'low', 'close', 'tick_volume', 'spread', 'real_volume')}
                for row in rates]
        return {'status': 'market_data_probe_only', 'server': expected_server, 'symbol': symbol,
            'received_us': received, 'tick': {'event_us': int(tick.time_msc)*1000, 'bid': float(tick.bid), 'ask': float(tick.ask)},
            'tick_age_s': (received-int(tick.time_msc)*1000)/1e6,
            'specification': {key: getattr(spec, key, None) for key in SPEC_FIELDS},
            'raw_m1_bars': bars, 'latest_bar_status': 'forming_or_last_session_bar; check timestamps/session',
            'limitations': ['Read-only code does not prove investor authorization; verify login type in the terminal.',
                'Tick volume is quote activity, not exchange traded volume. Real volume zero does not mean zero market activity.',
                'No balances, positions, orders, passwords or account number are exported.',
                'Broker chart price basis and session boundaries require verification before central ingestion.']}
    finally:
        api.shutdown()
