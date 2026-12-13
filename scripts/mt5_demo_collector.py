"""Pinned local XM demo market-data worker. No trading/account-data export."""
import json
from pathlib import Path
import sys
import time
from queue import Queue, Empty
from threading import Thread
from datetime import datetime, timezone


def collect():
    config = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    sys.path.insert(0, str(Path(config['package_path']).resolve()))
    import MetaTrader5 as api
    frames = {'1m':api.TIMEFRAME_M1, '5m':api.TIMEFRAME_M5, '15m':api.TIMEFRAME_M15,
              '1h':api.TIMEFRAME_H1, '4h':api.TIMEFRAME_H4, '1d':api.TIMEFRAME_D1,
              '1w':api.TIMEFRAME_W1, '1M':api.TIMEFRAME_MN1}
    commands=Queue(maxsize=8)
    def read_commands():
        for line in sys.stdin:
            try:commands.put(json.loads(line),timeout=1)
            except Exception:continue
    Thread(target=read_commands,daemon=True).start()
    if not api.initialize(config['terminal'], timeout=10000):
        raise RuntimeError('attach_failed')
    try:
        signature, observed, observed_mono, next_bars, bootstrap = None, 0, 0, 0, True
        while True:
            account, terminal = api.account_info(), api.terminal_info()
            if not(account and terminal and terminal.connected and
                   account.trade_mode == api.ACCOUNT_TRADE_MODE_DEMO and
                   account.login == config['expected_login'] and account.server == config['server']):
                raise RuntimeError('identity_or_connection_changed')
            spec = api.symbol_info(config['symbol'])
            if not spec or not spec.visible or spec.chart_mode != api.SYMBOL_CHART_MODE_BID:
                raise RuntimeError('symbol_or_chart_basis_changed')
            tick = api.symbol_info_tick(config['symbol'])
            if not tick or not 0 < tick.bid <= tick.ask:
                raise RuntimeError('quotes_unavailable')
            bars = {}
            if time.monotonic() >= next_bars:
                for frame, value in frames.items():
                    rows = api.copy_rates_from_pos(config['symbol'], value, 0, (300 if frame in ('1w','1M') else 600) if bootstrap else 3)
                    if rows is not None:
                        bars[frame] = [{k:int(r[k]) if k in ('time','tick_volume','spread','real_volume') else float(r[k])
                            for k in ('time','open','high','low','close','tick_volume','spread','real_volume')} for r in rows]
                next_bars = time.monotonic()+2
            # Terminal history downloads can block. Record availability AFTER
            # reads, then resample the quote; never backdate newly fetched bars.
            checked=api.account_info()
            if not(checked and checked.login==config['expected_login'] and checked.server==config['server'] and checked.trade_mode==api.ACCOUNT_TRADE_MODE_DEMO):
                raise RuntimeError('snapshot_identity_changed')
            tick=api.symbol_info_tick(config['symbol'])
            if not tick or not 0<tick.bid<=tick.ask:
                raise RuntimeError('quotes_unavailable')
            received = time.time_ns()//1000
            received_mono = time.perf_counter_ns()
            current = (tick.time_msc, tick.bid, tick.ask)
            if current != signature:
                signature, observed, observed_mono = current, received, received_mono
            # Bars are polled every 2s; quotes and transport heartbeat every .5s.
            fields = ('name','digits','point','trade_tick_size','trade_tick_value','trade_contract_size',
                      'currency_profit','volume_min','volume_max','volume_step','trade_stops_level','ticks_bookdepth')
            body = {'symbol':config['symbol'], 'server':config['server'], 'demo_verified':True,
                    'bootstrap':bootstrap, 'received_us':received, 'quote_observed_us':observed,
                    'received_mono_ns':received_mono,'quote_observed_mono_ns':observed_mono,
                    'clock_offset_s':config['clock_offset_s'], 'clock_status':'estimated_not_verified',
                    'clock_residual_s':round(tick.time_msc/1000-config['clock_offset_s']-received/1e6,3),
                    'tick':{k:getattr(tick,k) for k in ('time','time_msc','bid','ask','last','volume_real','flags')},
                    'bars':bars, 'specification':{k:getattr(spec,k,None) for k in fields},
                    'depth_status':'not_available_in_verified_demo_test', 'version':'xm-demo-collector-v3'}
            print(json.dumps(body,allow_nan=False,separators=(',',':')), flush=True)
            try:command=commands.get_nowait()
            except Empty:command=None
            if command:
                frame=command.get('frame');count=command.get('count',0);cutoff=command.get('before_source_s',0)
                if frame in frames and isinstance(count,int) and 1<=count<=740 and isinstance(cutoff,int) and cutoff>0:
                    # Explicitly requested source-clock cutoff. No credentials,
                    # symbol changes, settings changes or order calls accepted.
                    rows=api.copy_rates_from(config['symbol'],frames[frame],datetime.fromtimestamp(cutoff,timezone.utc),count)
                    checked=api.account_info()
                    if not(checked and checked.login==config['expected_login'] and checked.server==config['server'] and checked.trade_mode==api.ACCOUNT_TRADE_MODE_DEMO):
                        raise RuntimeError('history_identity_changed')
                    history={**body,'bootstrap':True,'history_job':command['request_id'],'bars':{}}
                    # Query may have waited for terminal history; receipt is now.
                    history['received_us']=time.time_ns()//1000
                    history['received_mono_ns']=time.perf_counter_ns()
                    if rows is not None:
                        history['bars'][frame]=[{k:int(r[k]) if k in ('time','tick_volume','spread','real_volume') else float(r[k])
                            for k in ('time','open','high','low','close','tick_volume','spread','real_volume')} for r in rows]
                    else:
                        history['history_error']='Terminal could not supply the requested history; available archive is preserved.'
                    print(json.dumps(history,allow_nan=False,separators=(',',':')),flush=True)
            bootstrap = False
            time.sleep(.5)
    finally:
        api.shutdown()


if __name__ == '__main__':
    try:
        collect()
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    except Exception:
        # Never print terminal/account objects, config, credentials or traceback.
        print(json.dumps({'error':'XM demo identity, terminal or connector check failed. Capture stopped.'}), flush=True)
