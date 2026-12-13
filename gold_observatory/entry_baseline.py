"""Frozen, deduplicated entry results. Lifecycle updates are never trades."""
import json
import math
import sqlite3
from collections import Counter,defaultdict
from pathlib import Path

from .models import digest,now_us
from .performance import metrics

VERSION='entry-baseline-v1'
RESOLVED={'stopped','target_reached','time_exit'}


def summarize(rows):
    result=metrics(rows)
    result['resolution_coverage']=result['resolved']/len(rows) if rows else None
    result['wins']=sum(r.get('net_r',0)>0 for r in rows if r.get('outcome') in RESOLVED and r.get('net_r') is not None)
    n=result['resolved'];wins=result['wins']
    if n:
        z=1.96;p=wins/n;den=1+z*z/n
        mid=(p+z*z/(2*n))/den;half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
        result['win_rate_interval_95']=[max(0,mid-half),min(1,mid+half)]
    else:result['win_rate_interval_95']=None
    for key in ('mae_r','mfe_r'):
        values=[r[key] for r in rows if r.get(key) is not None and r.get('outcome') in RESOLVED]
        result['mean_'+key]=sum(values)/len(values) if values else None
    result['evidence']='insufficient_resolved_paths' if n<30 else 'descriptive_only'
    result['interval_basis']='Wilson binomial interval; assumes independent trades. Serial dependence is not corrected.'
    result['drawdown_basis']='Chronological sum of resolved reference-trade R at exit, not broker mark-to-market equity drawdown.'
    return result


def build(path, cutoff=None, include_records=False):
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=3)
    db.row_factory=sqlite3.Row
    db.execute('BEGIN')
    try:
        maximum=db.execute('SELECT COALESCE(MAX(seq),0) FROM autonomous_updates').fetchone()[0]
        cutoff=maximum if cutoff is None else min(cutoff,maximum)
        latest=db.execute('''SELECT a.seq,a.body FROM autonomous_updates a JOIN
            (SELECT id,MAX(seq) seq FROM autonomous_updates WHERE seq<=? GROUP BY id) b ON a.seq=b.seq ORDER BY a.seq''',(cutoff,))
        rows=[];stages=Counter();unique=0;source_hashes=[]
        for record in latest:
            x=json.loads(record['body']);unique+=1;stages[x['stage']]+=1
            source_hashes.append([x['id'],record['seq'],digest(x)])
            p=x.get('paper')
            if not p:continue
            # Freeze the first actual simulated admission, not a later quote/feature.
            first=db.execute("SELECT seq,body FROM autonomous_updates WHERE id=? AND seq<=? AND stage='paper_active' ORDER BY seq LIMIT 1",(x['id'],cutoff)).fetchone()
            origin=json.loads(first['body']) if first else None
            denominator=p.get('risk',0)+p.get('additional_cost',0)
            outcome=x['stage'] if x['stage']!='paper_active' else 'open'
            net=p.get('net_r') if outcome in RESOLVED else None
            if not isinstance(net,(int,float)) or not math.isfinite(net) or denominator<=0 or origin is None:net=None
            row={'id':x['id'],'instrument':x['instrument'],'timeframe':x['timeframe'],'family':x['family'],
                'horizon':x['horizon'],'outcome':outcome,'net_r':net,'entry_us':p['entry_us'],
                'exit_us':p.get('exit_us',x['updated_us']),'cost_r':p.get('additional_cost',0)/denominator if denominator>0 else 0,
                'mae_r':p.get('mae',0)/denominator if denominator>0 else None,
                'mfe_r':p.get('mfe',0)/denominator if denominator>0 else None,
                'cost_profile_id':(p.get('cost_profile') or {}).get('id','unknown'),
                'admission_seq':first['seq'] if first else None,'admission_evidence_id':origin.get('last_evidence_id') if origin else None,
                'admission_available':origin is not None,'latest_seq':record['seq'],
                'research_code_hashes':origin.get('research_code_hashes') if origin else None}
            rows.append(row)
        cohorts=defaultdict(list)
        for r in rows:cohorts[r['instrument'],r['timeframe'],r['family'],r['cost_profile_id']].append(r)
        report={'version':VERSION,'cutoff_seq':cutoff,'created_us':now_us(),'unique_setups':unique,
            'lifecycle_updates':db.execute('SELECT COUNT(*) FROM autonomous_updates WHERE seq<=?',(cutoff,)).fetchone()[0],
            'latest_stage_counts':dict(stages),'summary':summarize(rows),
            'cohorts':[dict(instrument=k[0],timeframe=k[1],family=k[2],cost_profile_id=k[3],**summarize(v)) for k,v in sorted(cohorts.items())],
            'source_checksum':digest(source_hashes),'validated':False,
            'basis':'One latest state per setup at a frozen journal cutoff. Forward sampled-quote paper paths only. Open and unknown paths are excluded from hit rate/expectancy; they remain in coverage. Mixed cost profiles stay separate. No broker fills.'}
        if include_records:report['records']=rows
        report['checksum']=digest(report)
        return report
    finally:db.close()
