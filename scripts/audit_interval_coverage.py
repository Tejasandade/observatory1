"""Read-only current history coverage check for both markets and all intervals."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from gold_observatory.chart_history import archive_page
from gold_observatory.forecast_intervals import HISTORY,collect_rows,forecast_interval
from gold_observatory.models import FRAMES,now_us
from gold_observatory.timeframes import VIEW_FRAMES

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    cutoff=now_us();rows=[];started=time.monotonic()
    for instrument,tick in [('delta:PAXGUSD',.1),('delta:BTCUSD',.5)]:
        sources={f:archive_page('data/observatory.sqlite3',instrument,f,cutoff,600) for f in FRAMES}
        for frame,(_,base) in VIEW_FRAMES.items():
            data,meta=collect_rows(HISTORY,sources[base],instrument,frame,cutoff)
            result=forecast_interval(data,instrument,frame,cutoff,tick,meta)
            row=dict(instrument=instrument,timeframe=frame,status=result['status'],
                complete_bars=len(data),minimum_bars=result['readiness']['minimum_bars'],execution_eligible=False)
            if result['status']=='experimental':
                point=result['points'][1]
                row.update(next_start_us=point['start_us'],next_end_us=point['end_us'])
            rows.append(row)
        ready=sum(r['instrument']==instrument and r['status']=='experimental' for r in rows)
        print(json.dumps(dict(instrument=instrument,ready=ready,total=101)),flush=True)
    report=dict(checked_us=cutoff,rows=rows,elapsed_seconds=round(time.monotonic()-started,2),
        basis='Read-only data/readiness audit at a fixed cutoff using cached native candles plus the most recent recorded native candles. No forecast was issued, published or executed.')
    with a.output.open('x',encoding='utf-8') as target:json.dump(report,target,indent=2)

if __name__=='__main__':main()
