"""Bounded private diagnostics without changing signals or sending messages."""
import json
from pathlib import Path
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.models import now_us,digest
from gold_observatory.setup_history import page
from gold_observatory.telegram_settings import DEFAULTS


def run():
    now=now_us();after=now-24*3600_000_000
    db=sqlite3.connect((ROOT/'data/observatory.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=3)
    db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-2048')
    result={'checked_us':now,'markets':{},'execution_enabled':False}
    for market in ('delta:PAXGUSD','delta:BTCUSD'):
        stages=db.execute('SELECT stage,COUNT(*) FROM autonomous_updates WHERE instrument=? AND updated_us>=? GROUP BY stage',(market,after)).fetchall()
        reasons=db.execute("SELECT json_extract(body,'$.reason'),COUNT(*) FROM autonomous_updates WHERE instrument=? AND updated_us>=? GROUP BY 1 ORDER BY 2 DESC LIMIT 10",(market,after)).fetchall()
        history=page(db,market,scope='paper');latest=db.execute('SELECT body FROM decision_evidence WHERE instrument=? ORDER BY seq DESC LIMIT 1',(market,)).fetchone()
        evidence=json.loads(latest[0]) if latest else {}
        result['markets'][market]={'last_24h_lifecycle_updates':dict(stages),'recent_reasons':reasons,
            'paper_summary':history['summary'],'last_decision_us':evidence.get('available_us'),'last_decision_block':evidence.get('blocked'),
            'horizons':[{'timeframe':h['timeframe'],'last_available_us':(h.get('feature') or {}).get('available_us'),
                         'quality':(h.get('feature') or {}).get('quality')} for h in evidence.get('horizons',[])],
            'paper_trades':[{'id':x['id'],'timeframe':x['timeframe'],'stage':x['stage'],'entry_us':x['paper']['entry_us'],
                             'net_r':x['paper'].get('net_r')} for x in history['items']]}
    result['delivery']={'counts':dict(db.execute('SELECT status,COUNT(*) FROM alert_deliveries GROUP BY status')),
        'last_signal_updates':db.execute("SELECT json_extract(o.body,'$.instrument'),json_extract(o.body,'$.stage'),d.status,d.error,d.updated FROM alert_deliveries d JOIN telegram_outbox o ON o.id=d.alert_id WHERE json_extract(o.body,'$.kind')='signal' ORDER BY d.updated DESC LIMIT 6").fetchall()}
    db.close()
    config=json.loads((ROOT/'.secrets/telegram.json').read_text())
    result['subscriptions']={'configured':bool(config.get('token')),'enabled':bool(config.get('enabled')),
        'paired_users':len(config.get('user_chat_ids',{})),
        'preferences':[{k:({**DEFAULTS,**config.get('preferences',{}).get(user,{})})[k]
                        for k in ('entry_signals','trade_updates','instruments','timeframes')}
                       for user in config.get('user_chat_ids',{})]}
    result['scope']='Lifecycle counts are not independent trades or qualifying entries. Read-only journal/config checks; tokens/chat IDs excluded. No alert thresholds, old trade outcomes or subscriber preferences changed.'
    result['checksum']=digest(result)
    directory=ROOT/'artifacts/signal-history-20261102';directory.mkdir(parents=True,exist_ok=True)
    (directory/'diagnostic.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'paper_counts':{m:v['paper_summary'] for m,v in result['markets'].items()},'delivery':result['delivery']['counts'],'checksum':result['checksum']}))


if __name__=='__main__':run()
