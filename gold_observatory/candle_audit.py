"""Read closed native-candle revisions without changing the live projection."""
import json
import sqlite3
from pathlib import Path
from .models import FRAMES


def candle_audit(databases, instrument, frame, start, cache=None):
    if frame not in FRAMES:
        return {'revisions':[], 'message':'This interval is aggregated. Inspect its native source interval for individual provider revisions.'}
    end=start+FRAMES[frame]*1_000_000
    rows=[]
    for label,path in databases:
        path=Path(path)
        if not path.is_file():continue
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5) as db:
            result=db.execute("""SELECT seq,received_us,body FROM events INDEXED BY candle_history
                WHERE instrument=? AND kind='candle' AND json_extract(body,'$.payload.timeframe')=?
                AND event_us=? ORDER BY seq DESC LIMIT 101""",(instrument,frame,end)).fetchall()
        for seq,receipt,body in result[:100]:
            event=json.loads(body);p=event['payload']
            rows.append(dict(source=label,receipt_us=receipt,revision=event.get('ingest_revision',0),
                channel=event['channel'],**{k:p.get(k) for k in ('open','high','low','close','volume','volume_unit')}))
    if cache and instrument.startswith('delta:') and Path(cache).is_file():
        with sqlite3.connect(Path(cache).resolve().as_uri()+'?mode=ro',uri=True,timeout=5) as db:
            row=db.execute('SELECT open,high,low,close,volume,received_us FROM candles WHERE instrument=? AND frame=? AND start_s=?',(instrument,frame,start//1_000_000)).fetchone()
        if row:rows.append(dict(source='downloaded cache',receipt_us=row[5],revision=None,channel='downloaded OHLC',open=row[0],high=row[1],low=row[2],close=row[3],volume=row[4],volume_unit='contracts'))
    rows.sort(key=lambda x:x['receipt_us'])
    distinct={tuple(r[k] for k in ('open','high','low','close','volume')) for r in rows}
    return dict(instrument=instrument,timeframe=frame,start_us=start,end_us=end,revisions=rows,
                distinct_values=len(distinct),
                message='Stored closed provider observations only. Forming snapshots may change until close. Corrections remain journaled; downloaded cache is a separate source. This is total volume, not a measured buy/sell split.')
