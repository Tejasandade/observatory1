"""Small isolated paper worker: read-only market journal, separate append ledger."""
from __future__ import annotations

import argparse
import copy
from contextlib import closing
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import sqlite3
import threading
import time

from .paper_candidate import (ROOT, PLAN, LEDGER, VERSION, MARKET, FRAME,
    CandidateEngine, CandidateStore, hashes, load_plan, summarize)
from .features import MarketEngine
from .models import Candle, Event, Quote, Book, canonical, digest, now_us
from .storage import Store


def reader(path):
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=2)
    db.execute('PRAGMA query_only=ON');db.execute('PRAGMA cache_size=-2048')
    return db


def source_boundary(db):
    event=db.execute('SELECT seq,id FROM events ORDER BY seq DESC LIMIT 1').fetchone()
    depth=db.execute('SELECT seq,body FROM compressed_depth ORDER BY seq DESC LIMIT 1').fetchone()
    return {'events':{'seq':event[0],'id':event[1]} if event else {'seq':0,'id':None},
            'compressed_depth':{'seq':depth[0],'sha256':hashlib.sha256(depth[1]).hexdigest()} if depth else {'seq':0,'sha256':None}}


def check_boundary(db,boundary):
    e,d=boundary['events'],boundary['compressed_depth']
    if e['seq']:
        row=db.execute('SELECT id FROM events WHERE seq=?',(e['seq'],)).fetchone()
        if not row or row[0]!=e['id']:raise ValueError('Market journal identity changed')
    if d['seq']:
        row=db.execute('SELECT body FROM compressed_depth WHERE seq=?',(d['seq'],)).fetchone()
        if not row or hashlib.sha256(row[0]).hexdigest()!=d['sha256']:raise ValueError('Depth journal identity changed')


def register(source,telemetry,plan=PLAN):
    """Create-only registration after deployment; previously read prices stay development."""
    started=time.monotonic();status=json.loads(Path(telemetry).read_text(encoding='utf-8'))
    ctx=status.get('candidate_source') or {}
    if ctx.get('candidate_code_identity')!=digest(hashes()):raise ValueError('Running candidate code identity does not match registration code')
    offset=ctx.get('clock',{}).get('host_offset_s')
    if type(offset) not in (int,float) or not math.isfinite(offset) or abs(offset)>60:
        raise ValueError('Checked UTC offset is required')
    current=time.time_ns()//1000+int(offset*1e6)
    if (status.get('capture_failed') or ctx.get('blocked') or not ctx.get('quote_fresh') or ctx.get('clock',{}).get('status')!='checked'
        or not 0<=current-ctx.get('now_us',0)<=15_000_000):raise ValueError('Fresh checked runtime context is required')
    product=ctx.get('product') or {};tick=float(product.get('tick_size',0))
    if not 0<tick<100 or not 0<product.get('available_us',0)<=ctx['now_us']:raise ValueError('Verified PAXG product is unavailable')
    source=Path(source).resolve();plan=Path(plan).resolve()
    if plan.exists():raise FileExistsError('A candidate protocol already exists; preserve its evidence')
    with closing(reader(source)) as db:
        db.execute('BEGIN');boundary=source_boundary(db)
    stamp=max(time.time_ns()//1000+int(offset*1e6)+2_000_000,
              ctx['now_us']+int((time.monotonic()-started)*1e6)+3_000_000)
    profile={'instrument':MARKET,'allowance':1.25,'minimum_rr':1.5,'paper_enabled':True,
             'configured_us':stamp,'label':'Frozen PAXG research cost scenario; funding unverified',
             'basis':'1.25 quoted price units additional round-trip cost; bid/ask spread in fills. No verified funding or broker execution.'}
    profile['id']=digest(profile)
    report=ROOT/'artifacts/extended-entries-20261102/study.json'
    development=json.loads(report.read_text(encoding='utf-8'))
    if development['checksum']!=digest({k:v for k,v in development.items() if k!='checksum'}):raise ValueError('Development report checksum mismatch')
    p={'version':VERSION,'instrument':MARKET,'timeframe':FRAME,'registered_us':stamp,
       'entry_window_end_us':stamp+365*86400_000_000,'source_database':str(source),
       'source_boundary':boundary,'code_hashes':hashes(),'tick_size':tick,'product_snapshot':product,
       'cost_profile':profile,'development_report_checksum':development['checksum'],
       'rules':{'setup_engine':'independent-entry-v1; original closed follow-through, frozen exits and chase band',
                'higher_context':'Four contiguous fresh completed 1h closes, frozen at confirmation knowledge time',
                'maximum_additional_cost_to_price_risk':.25,'minimum_net_reward_risk':1.5,
                'holding_limit':'16 x 15m from sampled entry','maximum_quote_age_seconds':5,
                'maximum_observed_quote_gap_seconds':15,'entry_window_seconds':120,
                'quote_source':'Recorded checked top of book, approximately five-second archived samples'},
       'requirements':{'maximum_admissions':100,'minimum_resolved':95,'minimum_entry_days':60,
                       'minimum_resolution_coverage':.95,'minimum_runtime_coverage':.95,'maximum_drawdown_r':10,
                       'bootstrap_resamples':10000,'primary_tests':3},
       'scope':'Independent reference paper portfolio, separate from existing signals/accounts/alerts. First 100 admissions or at most 365 days, followed through their final outcomes. One fixed strategy; no interim promotion or tuning. Known news is recorded as context; this experiment does not represent per-account news approval. Sampled quotes cannot prove broker fills; funding is unverified/excluded. Probabilities and expected return are unset until independent evidence supports estimation.',
       'execution_enabled':False,'promotion_allowed':False}
    p['checksum']=digest(p);plan.parent.mkdir(parents=True,exist_ok=True)
    with plan.open('x',encoding='utf-8') as f:json.dump(p,f,indent=2,allow_nan=False)
    return p


class CandidateService:
    def __init__(self,source,context,plan=PLAN,ledger=LEDGER):
        self.source=Path(source);self.context=context;self.plan_path=Path(plan);self.ledger_path=Path(ledger)
        self.loaded_code_hashes=hashes()
        if self.source.resolve()==self.ledger_path.resolve():raise ValueError('Paper ledger must be separate from market journal')
        self.closed=threading.Event();self.lock=threading.Lock();self.thread=None
        self.view={'status':'awaiting_registration','execution_enabled':False,'promotion_allowed':False}

    def start(self):
        self.thread=threading.Thread(target=self.run,name='candlex-paxg-paper',daemon=True);self.thread.start()

    def stop(self):
        self.closed.set()
        if self.thread:self.thread.join(5)

    def snapshot(self):
        with self.lock:value=copy.deepcopy(self.view)
        worker=value.get('worker')
        if worker and worker.get('status')=='running' and now_us()-worker.get('heartbeat_us',0)>15_000_000:
            worker.update(status='stale',reason='Candidate worker heartbeat is stale')
        return value

    def publish(self,body):
        body=copy.deepcopy(body);body['trades']=body.get('trades',[])[-100:]
        with self.lock:self.view=body

    @staticmethod
    def schema(store):
        store.db.executescript('''CREATE TABLE IF NOT EXISTS candidate_inputs(
            seq INTEGER PRIMARY KEY, id TEXT UNIQUE NOT NULL, previous TEXT NOT NULL,
            kind TEXT NOT NULL, body TEXT NOT NULL, applied INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS candidate_meta(id INTEGER PRIMARY KEY CHECK(id=1),body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS candidate_state(id INTEGER PRIMARY KEY CHECK(id=1),body TEXT NOT NULL);''')
        store.db.commit()

    def log(self,kind,body):
        row=self.store.db.execute('SELECT id FROM candidate_inputs ORDER BY seq DESC LIMIT 1').fetchone()
        previous=row[0] if row else self.plan['checksum'];identifier=digest([previous,kind,body])
        with self.store.db:self.store.db.execute('INSERT INTO candidate_inputs(id,previous,kind,body) VALUES(?,?,?,?)',
                                                 (identifier,previous,kind,canonical(body)))
        return identifier

    def apply(self,kind,body,*,logged=True):
        if kind=='session':self.bind_plan()
        identifier=self.log(kind,body) if logged else body['_input_id']
        self.stamp=body['now_us']
        self.store.candidate_context=copy.deepcopy(body.get('context',{}).get('news',{}))
        self.store.evidence_ids={}
        if kind=='session':
            self.engine=MarketEngine()
            self.coach=CandidateEngine(self.store,self.plan,lambda:self.stamp,identifier)
            self.complete(identifier,logged);return
        if kind=='bootstrap':
            self.engine.apply(Event.model_validate(body['event']));self.complete(identifier,logged);return
        self.coach.input_id=identifier
        ctx=body['context'];product=ctx.get('product',{});block=ctx.get('blocked')
        if float(product.get('tick_size',0))!=self.plan['tick_size']:block='Product tick changed from the frozen candidate specification'
        frozen=self.plan.get('product_snapshot',{})
        for key in ('symbol','contract_value'):
            if key in frozen and product.get(key)!=frozen[key]:block='Contract metadata changed from the frozen candidate specification'
        self.coach.accepting=self.stamp<=self.plan['entry_window_end_us']
        self.coach.tick({MARKET:block} if block else {},unavailable=bool(block))
        if kind=='event':
            event=Event.model_validate(body['event'])
            prior=self.engine.series.get((MARKET,event.payload.timeframe),[]) if isinstance(event.payload,Candle) else []
            previous_end=prior[-1].event_us if prior else 0
            outputs=self.engine.apply(event)
            if isinstance(event.payload,Candle):
                if outputs and event.event_us>previous_end and event.received_us>=self.plan['registered_us']:
                    self.coach.on_candle(event,outputs[-1],self.engine,product,ctx.get('clock'),block)
            else:self.coach.on_quote(event,self.engine,product,ctx.get('clock'),block)
        self.complete(identifier,logged)

    def complete(self,identifier,logged):
        if logged:
            with self.store.db:self.store.db.execute('UPDATE candidate_inputs SET applied=1 WHERE id=?',(identifier,))

    def bind_plan(self):
        row=self.store.db.execute('SELECT body FROM candidate_meta WHERE id=1').fetchone()
        if row and row[0]!=canonical(self.plan):raise ValueError('Existing ledger belongs to a different frozen protocol')
        first=self.store.db.execute('SELECT previous FROM candidate_inputs ORDER BY seq LIMIT 1').fetchone()
        if first and first[0]!=self.plan['checksum']:raise ValueError('Existing input chain belongs to a different protocol')
        with self.store.db:self.store.db.execute('INSERT OR IGNORE INTO candidate_meta VALUES(1,?)',(canonical(self.plan),))

    def ready_context(self):
        health=self.context();ctx=copy.deepcopy(health.get('candidate_source') or {})
        now=max(now_us(),getattr(self,'stamp',0));runtime=health.get('runtime',{})
        reason=ctx.get('blocked')
        if runtime.get('state')!='ready' or not 0<=now-ctx.get('now_us',0)<=5_000_000:reason='Market runtime heartbeat is unavailable or stale'
        if ctx.get('clock',{}).get('status')!='checked':reason='UTC clock is not checked'
        if not ctx.get('product'):reason='Current product specification is unavailable'
        ctx['blocked']=reason
        return now,ctx

    def bootstrap(self,boundary):
        # Context comes only from candles physically present at this session's
        # source boundary. It cannot create a historical entry or resume a path.
        for frame in ('15m','1h'):
            rows=self.source_db.execute('''SELECT body FROM events WHERE instrument=? AND kind='candle'
                AND seq<=? AND event_us<=? AND json_extract(body,'$.payload.timeframe')=?
                ORDER BY event_us DESC,seq DESC LIMIT 90''',(MARKET,boundary['events']['seq'],self.stamp,frame))
            unique={}
            for (body,) in rows:
                e=Event.model_validate_json(body)
                if e.received_us<=self.stamp and e.payload.complete:unique.setdefault(e.payload.start_us,e)
            for e in sorted(unique.values(),key=lambda e:e.payload.start_us)[-40:]:
                self.apply('bootstrap',{'now_us':self.stamp,'event':e.model_dump()})

    def batch(self,cursors):
        self.source_db.execute('BEGIN')
        try:
            maximum=source_boundary(self.source_db)
            if any(maximum[k]['seq']<cursors[k] for k in cursors):raise ValueError('Market journal cursor moved backwards')
            ends={k:min(cursors[k]+(1000 if k=='events' else 100),v['seq']) for k,v in maximum.items()}
            rows=[]
            for seq,raw in self.source_db.execute("SELECT seq,body FROM events WHERE seq>? AND seq<=? AND instrument=? AND kind='candle' ORDER BY seq",
                    (cursors['events'],ends['events'],MARKET)):
                e=Event.model_validate_json(raw)
                if e.instrument!=MARKET:raise ValueError('Native candle source identity mismatch')
                if e.payload.timeframe in ('15m','1h'):rows.append(('events',seq,e,hashlib.sha256(raw.encode()).hexdigest()))
            for seq,raw in self.source_db.execute('SELECT seq,body FROM compressed_depth WHERE seq>? AND seq<=? AND instrument=? ORDER BY seq',
                    (cursors['compressed_depth'],ends['compressed_depth'],MARKET)):
                if len(raw)>1_000_000:raise ValueError('Depth snapshot exceeds candidate size budget')
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:decoded=stream.read(1_000_001)
                if len(decoded)>1_000_000:raise ValueError('Expanded depth snapshot exceeds candidate size budget')
                original=Event.model_validate(json.loads(decoded)['event'])
                if original.instrument!=MARKET or not isinstance(original.payload,Book) or original.payload.coverage!='full_book_checked':
                    raise ValueError('Expected same-market checked book snapshot')
                e=Event(instrument=MARKET,event_us=original.event_us,received_us=original.received_us,
                    channel='candidate:archived-top-of-book',native_id=original.identity(),historical=original.historical,
                    payload=Quote(bid=original.payload.bids[0].price,ask=original.payload.asks[0].price))
                rows.append(('compressed_depth',seq,e,hashlib.sha256(raw).hexdigest()))
            # Same-table sequence breaks receipt ties. A quote at exactly the
            # confirmation receipt cannot qualify: both times must follow it.
            rows.sort(key=lambda x:(x[2].received_us,0 if x[0]=='events' else 1,x[1]))
            return rows,ends
        finally:self.source_db.rollback()

    def run(self):
        self.store=self.source_db=None
        try:
            while not self.closed.is_set() and not self.plan_path.exists():self.closed.wait(1)
            if self.closed.is_set():return
            self.plan=load_plan(self.plan_path)
            if self.plan['code_hashes']!=self.loaded_code_hashes:raise ValueError('Candidate worker loaded different code; restart before registering')
            if str(self.source.resolve())!=self.plan['source_database']:raise ValueError('Candidate source path changed')
            self.ledger_path.parent.mkdir(parents=True,exist_ok=True)
            self.store=CandidateStore(str(self.ledger_path));self.schema(self.store);self.bind_plan()
            old=self.store.db.execute('SELECT body FROM candidate_state WHERE id=1').fetchone()
            state=json.loads(old[0]) if old else {'covered_us':0,'sessions':0}
            if state.get('status')=='complete':
                self.publish(summarize(self.store,self.plan,now_us(),state));return
            while not self.closed.is_set():
                stamp,ctx=self.ready_context()
                if not ctx['blocked'] and stamp>=self.plan['registered_us']:break
                self.publish({'status':'waiting_for_source','reason':ctx['blocked'],'execution_enabled':False});self.closed.wait(1)
            if self.closed.is_set():return
            self.source_db=reader(self.source);check_boundary(self.source_db,self.plan['source_boundary'])
            state['sessions']+=1
            restarting=self.store.db.execute('SELECT 1 FROM candidate_inputs LIMIT 1').fetchone() is not None
            self.stamp=stamp
            self.apply('session',{'now_us':stamp,'context':ctx,'protocol_checksum':self.plan['checksum']})
            self.source_db.execute('BEGIN')
            try:
                boundary=source_boundary(self.source_db) if restarting else self.plan['source_boundary']
                self.bootstrap(boundary)
            finally:self.source_db.rollback()
            cursors={k:v['seq'] for k,v in boundary.items()};previous=stamp;last_save=last_check=0;prior_good=False
            while not self.closed.is_set():
                stamp,ctx=self.ready_context()
                if stamp-last_check>=60_000_000:
                    load_plan(self.plan_path);check_boundary(self.source_db,self.plan['source_boundary']);last_check=stamp
                rows,ends=self.batch(cursors)
                for table,seq,event,sha in rows:
                    observed,context=self.ready_context()
                    if event.received_us>observed or event.event_us>observed:continue
                    if table=='compressed_depth' and not self.coach.items:continue
                    self.apply('event',{'now_us':observed,'event':event.model_dump(),'context':context,
                        'source':{'table':table,'seq':seq,'sha256':sha}})
                cursors=ends
                stamp,ctx=self.ready_context()
                if stamp-last_save>=5_000_000:
                    if self.coach.items:self.apply('tick',{'now_us':stamp,'context':ctx})
                    good=not ctx['blocked'] and ctx.get('quote_fresh',False)
                    coverage_end=self.plan['entry_window_end_us']
                    if self.coach.admissions>=self.plan['requirements']['maximum_admissions']:
                        coverage_end=min(coverage_end,self.store.db.execute("SELECT MAX(json_extract(body,'$.paper.entry_us')) FROM autonomous_updates WHERE stage='paper_active'").fetchone()[0])
                    if good and prior_good and 0<stamp-previous<=10_000_000:
                        state['covered_us']+=max(0,min(stamp,coverage_end)-max(previous,self.plan['registered_us']))
                    state.update(heartbeat_us=stamp,source_cursors=cursors,status='running' if not ctx['blocked'] else 'paused',
                        reason=ctx['blocked'] or (None if good else 'Checked-book source is stale; observation coverage is not accruing'))
                    with self.store.db:self.store.db.execute('INSERT OR REPLACE INTO candidate_state VALUES(1,?)',(canonical(state),))
                    result=summarize(self.store,self.plan,stamp,state)
                    if result['status']=='review_required':
                        if self.coach.items:
                            final_context=copy.deepcopy(ctx);final_context['blocked']='Fixed candidate collection is complete'
                            self.apply('tick',{'now_us':stamp,'context':final_context})
                        state.update(status='complete',reason='Fixed collection ended; review evidence before a separate experiment')
                        with self.store.db:self.store.db.execute('INSERT OR REPLACE INTO candidate_state VALUES(1,?)',(canonical(state),))
                        self.publish(summarize(self.store,self.plan,stamp,state));break
                    self.publish(result)
                    previous=stamp;prior_good=good;last_save=stamp
                self.closed.wait(.5)
            if self.coach.items:
                stamp,ctx=self.ready_context();ctx['blocked']='Candidate worker stopped; intervening quote path is unknown'
                self.apply('tick',{'now_us':stamp,'context':ctx})
        except Exception as error:
            # Only this experiment pauses. Capture, ordinary signals and alerts
            # remain under their existing supervisor and decision gate.
            if self.store and hasattr(self,'coach') and self.coach.items:
                try:
                    stamp,ctx=self.ready_context();ctx['blocked']='Candidate worker fault; intervening path is unknown'
                    self.apply('tick',{'now_us':stamp,'context':ctx})
                except Exception:pass
            result={}
            if self.store and hasattr(self,'coach'):
                try:result=summarize(self.store,self.plan,now_us(),{**state,'status':'paused','reason':str(error)[:300]})
                except Exception:pass
            self.publish({**result,'status':'paused','reason':str(error)[:300],'execution_enabled':False,'promotion_allowed':False})
        finally:
            if self.source_db:self.source_db.close()
            if self.store:self.store.close()


def verify(ledger,plan=PLAN):
    p=load_plan(plan);probe=CandidateService(p['source_database'],lambda:{},plan,ledger)
    probe.plan=p;probe.store=CandidateStore(':memory:');probe.schema(probe.store)
    try:
        previous=p['checksum'];count=0
        with closing(reader(ledger)) as db:
            db.execute('BEGIN')
            meta=db.execute('SELECT body FROM candidate_meta WHERE id=1').fetchone()
            if not meta or meta[0]!=canonical(p):raise ValueError('Ledger protocol binding mismatch')
            if not db.execute('SELECT 1 FROM candidate_inputs LIMIT 1').fetchone():raise ValueError('No candidate inputs to verify')
            if db.execute('SELECT 1 FROM candidate_inputs WHERE applied=0 LIMIT 1').fetchone():raise ValueError('Candidate input is unfinished; retry after the worker commits')
            for identifier,parent,kind,raw in db.execute('SELECT id,previous,kind,body FROM candidate_inputs ORDER BY seq'):
                body=json.loads(raw)
                if parent!=previous or digest([parent,kind,body])!=identifier:raise ValueError('Candidate input chain mismatch')
                if kind=='session' and body['protocol_checksum']!=p['checksum']:raise ValueError('Candidate session protocol changed')
                probe.apply(kind,{**body,'_input_id':identifier},logged=False);previous=identifier;count+=1
            expected=[r[0] for r in db.execute('SELECT body FROM autonomous_updates ORDER BY seq')]
        actual=[r[0] for r in probe.store.db.execute('SELECT body FROM autonomous_updates ORDER BY seq')]
        if actual!=expected:raise ValueError('Candidate trade/update reproduction mismatch')
        return {'verified':True,'inputs_replayed':count,'updates_reproduced':len(actual),
                'protocol_checksum':p['checksum'],'source_journal_opened':False,'execution_enabled':False}
    finally:probe.store.close()


def export_examples(ledger,destination,plan=PLAN):
    """Export observed trade outcomes and frozen inputs for later model training.

    Rejected setups do not acquire hypothetical winning labels. Time exits and
    interrupted paths remain censored for the target-before-stop target.
    """
    p=load_plan(plan);destination=Path(destination)
    with closing(reader(ledger)) as db:
        db.execute('BEGIN')
        meta=db.execute('SELECT body FROM candidate_meta WHERE id=1').fetchone()
        if not meta or meta[0]!=canonical(p):raise ValueError('Ledger protocol binding mismatch')
        rows=db.execute('''SELECT a.body FROM autonomous_updates a JOIN
            (SELECT id,MAX(seq) seq FROM autonomous_updates GROUP BY id) b ON a.seq=b.seq ORDER BY a.seq''')
        examples=[]
        for (raw,) in rows:
            item=json.loads(raw);paper=item.get('paper')
            if not paper or item.get('candidate_protocol')!=p['checksum']:continue
            if paper['entry_us']<p['registered_us']:raise ValueError('Candidate example predates registration')
            confirmed=item.get('candidate_confirmation') or {};feature=confirmed.get('primary_feature') or {}
            if feature.get('available_us',paper['entry_us']+1)>confirmed.get('cutoff_us',0):raise ValueError('Candidate feature was unavailable at confirmation')
            outcome=item['stage'];resolved=outcome in ('stopped','target_reached','time_exit')
            examples.append({'version':'candidate-trade-example-v1','protocol':p['checksum'],'id':item['id'],
                'entry_us':paper['entry_us'],'side':item['side'],'family':item['family'],
                'features':{'primary':feature,'higher':confirmed,'cost_policy':item.get('candidate_policy'),
                            'news':item.get('context_checks')},
                'entry':paper['entry'],'stop':item['plan']['stop'],'target':item['plan']['target'],
                'outcome':outcome,'net_r':paper.get('net_r') if resolved else None,
                'profitable':paper['net_r']>0 if resolved else None,
                'target_before_stop':True if outcome=='target_reached' else False if outcome=='stopped' else None,
                'label_status':'observed_sampled_quote_outcome' if resolved else 'unresolved_or_censored',
                'execution_enabled':False})
    body={'protocol':p['checksum'],'examples':examples,'count':len(examples),'fit_performed':False,
          'scope':'Independent paper examples only. No reconstructed labels or validated probability model. Funding/fills unverified.'}
    body['checksum']=digest(body);destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open('x',encoding='utf-8') as f:json.dump(body,f,indent=2,allow_nan=False)
    return {'exported':True,'examples':len(examples),'checksum':body['checksum'],'fit_performed':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--register',action='store_true');parser.add_argument('--verify',action='store_true')
    parser.add_argument('--export',type=Path)
    parser.add_argument('--source',type=Path,default=ROOT/'data/observatory.sqlite3')
    parser.add_argument('--telemetry',type=Path,default=ROOT/'artifacts/runtime-status.json')
    parser.add_argument('--plan',type=Path,default=PLAN);parser.add_argument('--ledger',type=Path,default=LEDGER)
    args=parser.parse_args()
    if args.register:
        p=register(args.source,args.telemetry,args.plan)
        result={'registered':True,'checksum':p['checksum'],'maximum_admissions':p['requirements']['maximum_admissions'],'execution_enabled':False}
    elif args.verify:result=verify(args.ledger,args.plan)
    elif args.export:result=export_examples(args.ledger,args.export,args.plan)
    else:parser.error('Choose --register, --verify or --export DESTINATION')
    print(json.dumps(result),flush=True)


if __name__=='__main__':main()
