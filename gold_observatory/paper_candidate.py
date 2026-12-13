"""One frozen PAXG 15m paper experiment. Never sends alerts or orders."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import random
from collections import defaultdict

from .autonomous import AutonomousEngine, PARAMETERS, geometry, quote_event, product_tick
from .entry_research import higher_direction
from .models import Candle, digest
from .performance import metrics
from .signal_decisions import entry_checks
from .storage import Store

VERSION = 'paxg15m-cost-aware-paper-v1'
MARKET = 'delta:PAXGUSD'
FRAME = '15m'
ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'artifacts/paxg15m-candidate-v1/protocol.json'
LEDGER = ROOT / 'data/paper-candidate/paxg15m-v1.sqlite3'
CODE = ('paper_candidate.py', 'paper_candidate_service.py', 'autonomous.py',
        'features.py', 'models.py', 'storage.py', 'clock.py', 'market_analyst.py',
        'signal_decisions.py', 'signal_intelligence.py', 'entry_variants.py', 'entry_research.py',
        'economic_calendar.py', 'market_news.py', 'timeframes.py', 'performance.py', 'runtime_host.py')


def hashes():
    return {n: digest((Path(__file__).parent / n).read_text(encoding='utf-8')) for n in CODE}


def load_plan(path=PLAN, *, check_code=True):
    path=Path(path)
    if path.stat().st_size > 100_000:raise ValueError('Candidate protocol exceeds size budget')
    p=json.loads(path.read_text(encoding='utf-8'))
    if p.get('checksum') != digest({k:v for k,v in p.items() if k!='checksum'}):raise ValueError('Candidate protocol checksum mismatch')
    if p.get('version')!=VERSION or p.get('instrument')!=MARKET or p.get('timeframe')!=FRAME:raise ValueError('Unknown candidate')
    if check_code and p['code_hashes']!=hashes():raise ValueError('Candidate code changed; keep this protocol and register a separate experiment')
    return p


def source_context(runtime, now):
    """Called on the market owner thread; the worker reads a detached copy."""
    from .clock import CLOCK
    product=getattr(runtime,'products',{}).get(MARKET,{})
    spec={k:copy.deepcopy(product[k]) for k in ('tick_size','contract_value','state','symbol') if k in product}
    if spec:
        identity=digest(spec);observed=getattr(runtime,'_candidate_product_observed',None)
        if not observed or observed['identity']!=identity:
            observed={'identity':identity,'available_us':now};runtime._candidate_product_observed=observed
        spec['available_us']=product.get('available_us') or observed['available_us']
        spec['availability_basis']='Provider timestamp' if product.get('available_us') else 'First observation by candidate context publisher; not the original acquisition time'
    blocked='Offline source' if runtime.offline else runtime.fatal
    if not blocked and runtime.clock_block():blocked='UTC clock is not checked'
    quote_source=getattr(runtime,'health',{}).get((MARKET,'book_full'),{})
    quote_fresh=(not quote_source.get('error') and all(type(quote_source.get(k)) in (int,float)
        and 0<=now-quote_source[k]<=5_000_000 for k in ('event_us','received_us')))
    from .economic_calendar import view as calendar_view
    from .market_news import view as news_view
    calendar=calendar_view(now=now);news=news_view(now=now)
    known={'role':'Recorded reference context; no per-account news approval or directional news vote',
        'calendar':{'healthy':calendar.get('healthy',False),'updated_us':calendar.get('updated_us'),
                    'events':[e for e in calendar['events'] if e['at_us']<=now+4*3600_000_000 and (e.get('end_us') or e['at_us'])>=now-300_000_000]},
        'releases':{'status':news['status'],'checked_us':news.get('checked_us'),
                    'items':[e for e in news['items'] if now-6*3600_000_000<=e['published_us']<=e['observed_us']<=now][:5]}}
    return {'now_us':now,'blocked':blocked,'clock':CLOCK.status(),'news':known,
            'candidate_code_identity':getattr(runtime,'_candidate_code_identity',None),
            'quote_fresh':quote_fresh,'quote_source':{k:quote_source.get(k) for k in ('event_us','received_us','error')},
            'product':spec}


class CandidateStore(Store):
    """Freeze advisory news with each input instead of rereading it on replay.

    The shared engine computes advisory fields from current caches. Its trading
    arithmetic does not depend on them. Normalize only this separate experiment's
    evidence to the context actually captured with its causal input.
    """
    def __init__(self,path):
        self.candidate_context={};self.evidence_ids={}
        super().__init__(path)

    def save_decision_evidence(self,row):
        value=copy.deepcopy(row);old=value.pop('id')
        if 'entry_context' in value:value['entry_context']=copy.deepcopy(self.candidate_context)
        value['id']=digest(value);self.evidence_ids[old]=value['id']
        super().save_decision_evidence(value)


class CandidateEngine(AutonomousEngine):
    """Own state/portfolio, reusing the unchanged structural setup engine.

    The higher-frame observation freezes when confirmation becomes known.
    The cost ratio is assessed on the actual first qualifying sampled quote.
    Rejected candidates release this portfolio to consider later setups.
    """
    def __init__(self, store, protocol, clock, input_id=None):
        self.protocol=protocol;self.input_id=input_id;self.market_engine=None
        self.accepting=True
        super().__init__(store,clock)
        self.admissions=store.db.execute("SELECT COUNT(DISTINCT id) FROM autonomous_updates WHERE stage='paper_active'").fetchone()[0]

    def profile(self, instrument):
        return copy.deepcopy(self.protocol['cost_profile']) if instrument==MARKET else super().profile(instrument)

    def change(self, item, stage, reason, evidence_id=None):
        item['candidate_protocol']=self.protocol['checksum']
        item['candidate_input_id']=self.input_id
        if evidence_id:evidence_id=self.store.evidence_ids.get(evidence_id,evidence_id)
        if stage in ('candidate','paper_active') and 'context_checks' in item:
            item['context_checks']=copy.deepcopy(self.store.candidate_context)
        if item.get('confirmed_us') and 'candidate_confirmation' not in item and self.market_engine is not None:
            cutoff=item['confirmed_us']
            events=[e for e in self.market_engine.series.get((MARKET,'1h'),[])
                    if e.received_us<=cutoff and e.event_us<=cutoff]
            bars=[e.payload.model_dump() for e in events]
            item['candidate_confirmation']={'cutoff_us':cutoff,'higher_timeframe':'1h',
                'direction':higher_direction(bars,cutoff),
                'primary_feature':copy.deepcopy(next((f for f in self.market_engine.features.get((MARKET,FRAME),[])
                    if f['id']==item.get('confirmation_feature_id') and f['available_us']<=cutoff),None)),
                'observations':[{'id':e.identity(),'received_us':e.received_us,'candle':e.payload.model_dump()} for e in events[-4:]]}
        super().change(item,stage,reason,evidence_id)

    def on_candle(self, event, feature, engine, product=None, clock_status=None, blocked=None):
        self.market_engine=engine
        if event.instrument!=MARKET or event.payload.timeframe!=FRAME:return
        if not self.accepting or self.admissions>=self.protocol['requirements']['maximum_admissions']:return
        super().on_candle(event,feature,engine,product,clock_status,blocked)

    def on_quote(self, event, engine, product=None, clock_status=None, blocked=None):
        self.market_engine=engine;now=self.clock();q=quote_event(event,now)
        if not q or event.instrument!=MARKET:return
        for item in list(self.items.values()):
            if item.get('paper') or not item.get('confirmed_us'):continue
            if not self.accepting or self.admissions>=self.protocol['requirements']['maximum_admissions']:
                self.change(item,'cancelled','The predeclared candidate entry window is closed')
                self.items.pop(item['id'],None);continue
            g=geometry(item,q,self.profile(MARKET))
            # A filter is evaluated only at a quote eligible under the base
            # strategy. Off-band/stale/pre-confirmation quotes cannot reject it.
            probe={**item,'stage':'candidate','geometry':g,'last_quote':q}
            if blocked or product_tick(product)!=item['tick_size'] or (product or {}).get('available_us',0)>now:
                continue
            if entry_checks(probe,now,profile=self.profile(MARKET)):continue
            context=item.get('candidate_confirmation',{})
            direction=1 if item['side']=='long' else -1
            feature=next((f for f in engine.features.get((MARKET,FRAME),[])
                          if f['id']==item.get('confirmation_feature_id') and f['available_us']<=item['confirmed_us']),None)
            allowed=(feature is not None and feature['quality']['ready'] and
                     context.get('direction')==direction and g['additional_cost']/g['risk']<=.25)
            item['candidate_policy']={'allowed':bool(allowed),'higher_direction':context.get('direction'),
                'cost_to_price_risk':g['additional_cost']/g['risk'],'assessed_quote_id':event.identity(),
                'assessed_us':now,'probability':None,'expected_net_r':None}
            if not allowed:
                self.change(item,'cancelled','Frozen candidate filter rejected higher-frame context or cost relative to risk')
                self.items.pop(item['id'],None)
        before={x['id'] for x in self.items.values() if x.get('paper')}
        super().on_quote(event,engine,product,clock_status,blocked)
        self.admissions+=sum(x.get('paper') is not None and x['id'] not in before for x in self.items.values())


def summarize(store, protocol, now, worker):
    """One latest state per candidate, preserving interrupted paths."""
    rows=store.db.execute('''SELECT a.body FROM autonomous_updates a JOIN
        (SELECT id,MAX(seq) seq FROM autonomous_updates GROUP BY id) b ON a.seq=b.seq ORDER BY a.seq''')
    trades=[];active=[];recent=[]
    for (body,) in rows:
        x=json.loads(body)
        if x.get('candidate_protocol')!=protocol['checksum']:continue
        if x.get('stage') not in ('cancelled','expired','invalidated','suspended','stopped','target_reached','time_exit'):
            active.append(x)
        recent.append({k:x.get(k) for k in ('id','side','stage','reason','updated_us','candidate_policy')})
        p=x.get('paper')
        if not p:continue
        outcome=x['stage'] if x['stage']!='paper_active' else 'open'
        net=p.get('net_r') if outcome in ('stopped','target_reached','time_exit') else None
        trades.append({'id':x['id'],'side':x['side'],'family':x['family'],'entry_us':p['entry_us'],
            'entry':p['entry'],'stop':x['plan']['stop'],'target':x['plan']['target'],
            'exit_us':p.get('exit_us'),'exit':p.get('exit'),'risk':p['risk'],
            'additional_cost':p['additional_cost'],'outcome':outcome,'net_r':net,
            'confirmation':x.get('candidate_confirmation'),'policy':x.get('candidate_policy'),
            'admission_news_context':x.get('context_checks'),
            'cost_r':p['additional_cost']/(p['risk']+p['additional_cost']),
            'funding':'Unverified; excluded from this declared-cost paper scenario'})
    result=metrics(trades)
    result['resolution_coverage']=result['resolved']/len(trades) if trades else None
    resolved=[t for t in trades if t['net_r'] is not None]
    stress=[(t['net_r']-t['cost_r'])/(1+t['cost_r']) for t in resolved]
    groups=defaultdict(list)
    for t in resolved:groups[t['entry_us']//86400_000_000].append(t['net_r'])
    req=protocol['requirements'];reasons=[];interval=None
    collection_closed=len(trades)>=req['maximum_admissions'] or now>=protocol['entry_window_end_us']
    final=collection_closed and not result['open']
    if not final:reasons.append('Fixed admission sample or final outcome window remains open')
    if len(resolved)<req['minimum_resolved']:reasons.append('Insufficient resolved candidate trades')
    if len(groups)<req['minimum_entry_days']:reasons.append('Insufficient distinct UTC entry days')
    if not trades or len(resolved)/len(trades)<req['minimum_resolution_coverage']:reasons.append('Interrupted/open-path coverage below the requirement')
    coverage_end=min(now,protocol['entry_window_end_us'],max(t['entry_us'] for t in trades) if len(trades)>=req['maximum_admissions'] else now)
    elapsed=max(1,coverage_end-protocol['registered_us'])
    observed=min(1,worker.get('covered_us',0)/elapsed)
    if observed<req['minimum_runtime_coverage']:reasons.append('Runtime observation coverage below the requirement')
    # Avoid repeated/bootstrap-heavy inference before a final fixed-window review.
    if final and len(resolved)>=req['minimum_resolved'] and len(groups)>=req['minimum_entry_days']:
        days=list(groups.values());rng=random.Random(protocol['checksum']);means=[]
        for _ in range(10000):
            sample=[days[rng.randrange(len(days))] for _ in days]
            means.append(sum(map(sum,sample))/sum(map(len,sample)))
        means.sort();tail=int(len(means)*.025/3)
        interval=[means[tail],means[-tail-1]]
    if interval is None or interval[0]<=0:reasons.append('Positive day-clustered net expectancy is not established')
    if not stress or sum(stress)/len(stress)<=0:reasons.append('Doubled additional-cost sensitivity has not passed')
    if result['max_drawdown_r']>req['maximum_drawdown_r']:reasons.append('Realized paper drawdown exceeded the frozen research budget')
    return {'version':VERSION,'status':'review_required' if final else 'awaiting_final_outcome' if collection_closed else 'collecting',
        'protocol_checksum':protocol['checksum'],'instrument':MARKET,'timeframe':FRAME,
        'registered_us':protocol['registered_us'],'entry_window_end_us':protocol['entry_window_end_us'],
        'rules':protocol['rules'],'requirements':req,'summary':result,'entry_days':len(groups),
        'double_cost_mean_r':sum(stress)/len(stress) if stress else None,'daily_mean_interval':interval,
        'runtime_observed_fraction':observed,'worker':worker,'active':active,'recent':recent[-20:][::-1],
        'trades':trades,'validation':{'status':'paper_research_gate_passed' if not reasons else 'not_established','reasons':reasons},
        'probability':None,'expected_net_r':None,'execution_enabled':False,'promotion_allowed':False,
        'trading_reliability_established':False,
        'scope':protocol['scope']}
