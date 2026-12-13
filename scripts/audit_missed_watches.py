"""Read-only trace of the three reported PAXG watches; no invented trades."""
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.models import digest

IDS=['694bbf1097b3072fba8ed2533f9fee8ca44015a0ad9cd9fd90b48077343facbd',
     '4263b8d13fc256e925c70053277c62b40193c32954ea535d043645a2ebac8c76',
     '9937b46f851b0baf2745930a377c95c3ac34c5c70bb1c2e4aa91f1aa6aa034d6']
DEST=ROOT/'artifacts/watch-audit-20261102'


def run():
    DEST.mkdir(exist_ok=True);db=sqlite3.connect((ROOT/'data/observatory.sqlite3').as_uri()+'?mode=ro',uri=True,timeout=2)
    db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-2048');started=time.monotonic()
    db.set_progress_handler(lambda:int(time.monotonic()-started>20),10000)
    out={'checked_utc':datetime.now(timezone.utc).isoformat(),'cases':[],'live_writes':False,'notifications_sent':False}
    for identifier in IDS:
        states=[json.loads(r[0]) for r in db.execute('SELECT body FROM autonomous_updates WHERE id=? ORDER BY seq',(identifier,))]
        first=states[0];end=min(first['created_us']+30*60_000_000,int(time.time()*1e6));market=first['instrument'];target=first['plan']['target'];long=first['side']=='long'
        case={'id':identifier,'instrument':market,'timeframe':first['timeframe'],'created_us':first['created_us'],
              'origin_end_us':first['origin_end_us'],'boundary':first['boundary'],'target':target,'stop':first['plan']['stop'],
              'retest_threshold':first['boundary']+(.15 if long else -.15)*first['atr'],
              'states':[{k:s.get(k) for k in ('stage','phase','updated_us','confirmed_us','reason','bars_waited')} for s in states],
              'any_recorded_confirmation':any(s.get('confirmed_us') for s in states),'any_recorded_paper_entry':any(s.get('paper') for s in states),
              'first_observed_objective_quote':None,'later_closed_candles':[],'telegram':[]}
        for seq,raw in db.execute('SELECT seq,body FROM compressed_depth WHERE instrument=? AND event_us>? AND event_us<? ORDER BY event_us,received_us LIMIT 1000',(market,first['created_us'],end)):
            decoded=gzip.decompress(raw)
            if len(decoded)>2_000_000:raise ValueError('Oversized recorded book')
            e=json.loads(decoded)['event'];p=e['payload'];bid=p['bids'][0]['price'];ask=p['asks'][0]['price']
            if (bid>=target if long else ask<=target) and 0<=e['received_us']-e['event_us']<=5_000_000:
                case['first_observed_objective_quote']={'seq':seq,'event_us':e['event_us'],'received_us':e['received_us'],'bid':bid,'ask':ask,
                    'compressed_source_sha256':hashlib.sha256(raw).hexdigest(),'sampling':'Saved checked book every 5 seconds; not exact first market touch.'};break
        for raw, in db.execute("SELECT body FROM events WHERE instrument=? AND kind='candle' AND event_us>? AND event_us<=? ORDER BY event_us LIMIT 180",(market,first['origin_end_us'],end)):
            e=json.loads(raw);c=e['payload']
            if c['timeframe']!=first['timeframe'] or e.get('historical') or not c['complete']:continue
            touch=c['low']<=case['retest_threshold'] if long else c['high']>=case['retest_threshold']
            direction=c['close']>c['open'] if long else c['close']<c['open']
            outside=c['close']>first['boundary'] if long else c['close']<first['boundary']
            case['later_closed_candles'].append({k:c[k] for k in ('start_us','end_us','open','high','low','close')}|
                {'received_us':e['received_us'],'held_retest':touch and direction and outside})
        for created,raw,status,attempts,updated in db.execute('SELECT o.created_us,o.body,d.status,d.attempts,d.updated FROM telegram_outbox o JOIN alert_deliveries d ON d.alert_id=o.id WHERE json_extract(o.body,\'$.source_id\')=?',(identifier,)):
            row=json.loads(raw);source=row.get('updated_us');case['telegram'].append({'phase':row.get('watch_phase'),'source_updated_us':source,'queued_us':created,
                'status':status,'attempts':attempts,'api_ack_or_status_us':int(updated*1e6),'source_to_ack_s':updated-source/1e6 if source else None,
                'queue_to_ack_s':updated-created/1e6,'device_display_time_observed':False})
        out['cases'].append(case)
    db.close();out['checksum']=digest(out)
    with (DEST/'reported-cases.json').open('x',encoding='utf-8') as f:json.dump(out,f,indent=2)
    print(json.dumps({'cases':[{'frame':c['timeframe'],'target':c['target'],'confirmed':c['any_recorded_confirmation'],
        'objective_quote':c['first_observed_objective_quote'],'latency_s':[round(x['source_to_ack_s'],3) for x in c['telegram']]} for c in out['cases']],
        'checksum':out['checksum']}))


if __name__=='__main__':run()
