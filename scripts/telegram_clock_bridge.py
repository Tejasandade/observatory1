"""Clock repair and message presentation for an already-running app.

The source fix uses checked application UTC. This short-lived collector applies
that fix without restarting open paper paths. The original app remains the sole
Telegram sender. Presentation updates edit existing delivered messages without
creating another notification. Exit automatically when that app PID changes;
its next process loads the corrected clock and format implementation directly.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory.telegram_alerts import TelegramAlerts
from gold_observatory.telegram_presentation import TelegramPresentation


def checked_time(db,host_now):
    row=db.execute('SELECT body FROM clock_calibrations ORDER BY rowid DESC LIMIT 1').fetchone()
    if not row:raise ValueError('Waiting for application UTC calibration')
    c=json.loads(row[0]);offset=float(c['offset_s'])
    if not -60<=host_now-c['host_us']/1e6<=1800 or abs(offset)>60 or c['uncertainty_s']>1 or len(c.get('samples',[]))<2:
        raise ValueError('Application UTC calibration is unavailable or expired')
    return host_now+offset


def run(app_pid,once=False):
    artifacts=ROOT/'artifacts';proof=artifacts/'telegram-clock-bridge.json';lock_path=artifacts/'telegram-clock-bridge.lock'
    # A second repair process must not race the first process's cursors.
    with lock_path.open('a+b') as lock:
        if lock.seek(0,2)==0:lock.write(b'0');lock.flush()
        lock.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with closing(sqlite3.connect((ROOT/'data/observatory.sqlite3').as_uri()+'?mode=rw',uri=True,timeout=5)) as db,closing(sqlite3.connect((ROOT/'.secrets/pilot/access.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=5)) as accounts:
            current=[checked_time(db,time.time())]
            collector=TelegramAlerts(SimpleNamespace(db=db),ROOT/'.secrets/telegram.json',clock=lambda:current[0],
                collector_only=True,cursor_prefix=f'clock-bridge-{app_pid}:')
            collector.accounts=lambda:{u:{'username':u,'role':r,'enabled':bool(e)} for u,r,e in accounts.execute('SELECT username,role,enabled FROM users')}
            presentation=TelegramPresentation(collector)
            recovered=False;last_tick=0;recovery_ids=[]
            while True:
                try:
                    status=json.loads((artifacts/'pilot-status.json').read_text(encoding='utf-8-sig'))
                    if status.get('app_pid')!=app_pid:
                        proof.write_text(json.dumps({'state':'retired','reason':'Source app changed; new app loads the corrected worker','app_pid':app_pid,'collector_pid':os.getpid()}),encoding='utf-8');return
                    current[0]=checked_time(db,time.time())
                    health=json.loads((artifacts/'runtime-status.json').read_text(encoding='utf-8'))
                    if health.get('pid')!=app_pid or health.get('capture_failed') or not 0<=current[0]-health['updated_us']/1e6<=45:
                        raise ValueError('Waiting for a fresh, healthy source app')
                    config=collector.settings.read()
                    if not config.get('enabled') or not config.get('token'):raise ValueError('Telegram delivery is disabled')
                    if not recovered or last_tick and current[0]-last_tick>120:
                        since=min(config.get('subscription_since_us',{}).values(),default=config.get('enabled_since_us',int(current[0]*1e6)))
                        recovery_ids=collector.recover_paper_status(config,since);recovered=True
                    collector.collect(config);last_tick=current[0]
                    try:formatted=presentation.tick(config)
                    except Exception:
                        # Appearance must never stop causal signal collection.
                        formatted={'status':'deferred','error':'Presentation update unavailable; signal collection continues'}
                    cursor=db.execute('SELECT value FROM telegram_cursors WHERE name=?',(collector.cursor_prefix+'autonomous_updates',)).fetchone()[0]
                    proof.write_text(json.dumps({'state':'queued_once' if once else 'active','collector_pid':os.getpid(),
                        'app_pid':app_pid,'checked_us':int(current[0]*1e6),'collector_only':True,'sole_sender':'existing application',
                        'recovered_message_ids':recovery_ids,'cursor':cursor,'presentation':formatted,'error':None},indent=2),encoding='utf-8')
                    if once:
                        print(json.dumps({'queued_recovery_statuses':len(recovery_ids),'collector_only':True,'app_pid':app_pid}));return
                except (OSError,ValueError,sqlite3.Error) as error:
                    proof.write_text(json.dumps({'state':'waiting','app_pid':app_pid,'collector_pid':os.getpid(),
                        'collector_only':True,'error':str(error),'host_updated':time.time()}),encoding='utf-8')
                    if once:raise
                time.sleep(2)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--app-pid',required=True,type=int);parser.add_argument('--once',action='store_true')
    args=parser.parse_args();run(args.app_pid,args.once)
