"""Descriptive, chronological paper statistics; unknown paths are excluded."""
import json
import math


def metrics(rows):
    resolved=[r for r in rows if isinstance(r.get('net_r'),(int,float)) and math.isfinite(r['net_r']) and not r.get('ambiguous')]
    resolved.sort(key=lambda r:(r.get('exit_us',0),r.get('id','')))
    equity=peak=drawdown=0.
    for r in resolved:
        equity+=r['net_r'];peak=max(peak,equity);drawdown=max(drawdown,peak-equity)
    wins=sum(r['net_r']>0 for r in resolved);gains=sum(max(0,r['net_r']) for r in resolved);loss=-sum(min(0,r['net_r']) for r in resolved)
    return {'total':len(rows),'resolved':len(resolved),'unknown':sum(r.get('outcome') in ('unknown_gap','suspended') for r in rows),
        'ambiguous':sum(bool(r.get('ambiguous')) for r in rows),'open':sum(r.get('outcome')=='open' for r in rows),
        'win_rate':wins/len(resolved) if resolved else None,'mean_net_r':equity/len(resolved) if resolved else None,
        'sum_net_r':equity,'max_drawdown_r':drawdown,'profit_factor':gains/loss if loss else None,
        'mean_cost_r':sum(r.get('cost_r',0) for r in resolved)/len(resolved) if resolved else None}


def grouped(rows):
    groups={}
    for r in rows:
        key=(r.get('family','manual'),r.get('timeframe','?'),r.get('horizon','?'))
        groups.setdefault(key,[]).append(r)
    return [{'family':k[0],'timeframe':k[1],'horizon':k[2],**metrics(v)} for k,v in sorted(groups.items())]


def forward_report(store,instrument):
    query='''SELECT a.body FROM autonomous_updates a JOIN
        (SELECT id,MAX(seq) seq FROM autonomous_updates WHERE instrument=? GROUP BY id) b ON a.seq=b.seq ORDER BY a.seq'''
    rows=[]
    for (body,) in store.db.execute(query,(instrument,)):
        x=json.loads(body);p=x.get('paper')
        if not p:continue
        risk=p.get('risk',0)+p.get('additional_cost',0)
        rows.append({'id':x['id'],'family':x['family'],'timeframe':x['timeframe'],'horizon':x['horizon'],
            'outcome':x['stage'] if x['stage']!='paper_active' else 'open','net_r':p.get('net_r'),
            'exit_us':p.get('exit_us',x['updated_us']),'cost_r':p.get('additional_cost',0)/risk if risk else 0})
    return {'instrument':instrument,'basis':'Forward sampled quote paper paths; configured cost scenarios. R uses risk plus the declared additional cost. Unknown paths excluded; no broker fills.',
            'summary':metrics(rows),'groups':grouped(rows),'validated':False}
