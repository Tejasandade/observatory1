"""Sampled-flow challenger: isolated reads, immutable issues, fixed future proof.

The current price model continues serving the client until the separate flow
candidate passes its registered prospective gates. No orders are connected.
"""
import asyncio
import copy
import gzip
import hashlib
import io
import json
import math
import sqlite3
from pathlib import Path

from .advanced_minute_features import FEATURE_NAMES as PRICE_NAMES, advanced_features
from .directional_evidence import PROOF_RULES, evaluate
from .microstructure import FEATURE_NAMES as FLOW_NAMES, read_flow
from .minute_features import MINUTE, PARENT
from .models import canonical, digest, now_us
from .research_features import calibrated, label, portable_predict

FEATURE_NAMES=PRICE_NAMES+FLOW_NAMES


def code_fingerprint():
    names=('flow_forecast.py','directional_evidence.py','microstructure.py','advanced_minute_features.py','minute_features.py','research_features.py')
    return {name:hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest() for name in names}


def validate(bundle):
    if (bundle.get('schema')!='candlex-flow-v1' or bundle.get('version')!='sampled-flow-next-v1'
            or bundle.get('feature_names')!=FEATURE_NAMES or bundle.get('instrument')!='delta:PAXGUSD'
            or bundle.get('timeframe')!='5m' or bundle.get('phase')!=4
            or bundle.get('execution_eligible') is not False or bundle.get('promotion_status')!='prospective_shadow_only'):
        raise ValueError('Invalid flow model contract')
    def finite(v):
        if isinstance(v,dict):
            for value in v.values():finite(value)
        elif isinstance(v,list):
            for value in v:finite(value)
        elif isinstance(v,(int,float)) and not math.isfinite(v):raise ValueError('Invalid flow numeric value')
    finite(bundle)
    if not 0<bundle['tick_size']<1:raise ValueError('Invalid flow tick')
    for key in ('feature_low','feature_high'):
        if len(bundle[key])!=len(FEATURE_NAMES):raise ValueError('Invalid flow feature dimensions')
    prior=bundle['frequency_baseline']
    if len(prior)!=3 or any(not 0<=v<=1 for v in prior) or abs(sum(prior)-1)>1e-6:raise ValueError('Invalid flow frequency baseline')
    for name,width in (('candidate',len(FEATURE_NAMES)),('control',len(PRICE_NAMES))):
        h=bundle['heads'][name];m=h['model']
        if not .1<=h['temperature']<=10:raise ValueError('Invalid flow calibration')
        if m['kind']=='prior':
            p=m['probabilities']
            if len(p)!=3 or any(not 0<=v<=1 for v in p) or abs(sum(p)-1)>1e-6:raise ValueError('Invalid flow prior')
            continue
        classes=m['classes'];outputs=1 if len(classes)==2 else len(classes)
        if not 2<=len(classes)<=3 or len(set(classes))!=len(classes) or any(c not in (0,1,2) for c in classes):
            raise ValueError('Invalid flow classes')
        if m['kind']=='logistic':
            if (len(m['mean'])!=width or len(m['scale'])!=width or any(v<=0 for v in m['scale'])
                    or len(m['intercepts'])!=outputs or len(m['coefficients'])!=outputs
                    or any(len(row)!=width for row in m['coefficients'])):raise ValueError('Invalid flow linear model')
        elif m['kind']=='trees':
            if len(m['baseline'])!=outputs or not 1<=len(m['stages'])<=128:raise ValueError('Invalid flow trees')
            for stage in m['stages']:
                if len(stage)!=outputs:raise ValueError('Invalid flow tree outputs')
                for nodes in stage:
                    if not 1<=len(nodes)<=31:raise ValueError('Invalid flow tree budget')
                    def walk(index,path):
                        if not isinstance(index,int) or not 0<=index<len(nodes) or index in path or len(path)>=32:
                            raise ValueError('Invalid flow tree path')
                        n=nodes[index]
                        if len(n)!=6 or not isinstance(n[5],bool):raise ValueError('Invalid flow tree node')
                        if not n[5]:
                            if not isinstance(n[1],int) or not 0<=n[1]<width:raise ValueError('Invalid flow tree feature')
                            walk(n[3],path|{index});walk(n[4],path|{index})
                    walk(0,set())
        else:raise ValueError('Unsupported flow predictor')
    p=bundle['partitions']
    if not p['trained_through_us']<p['calibrated_through_us']<p['test_start_us']<p['test_end_us']:
        raise ValueError('Invalid flow chronology')
    return bundle


def named(p):return dict(zip(('down','flat','up'),p))


class FlowResearch:
    def __init__(self,store,started_us,root='data/forecast-research',clock=now_us):
        self.db=store.db;self.started_us=started_us;self.root=Path(root);self.clock=clock
        self.bundle=None;self.plan=None;self.stamp=None;self.error=None;self.current=None;self.quality=None
        self.last_parent=None;self.proof=None;self.proof_at=0;self.resolve_at=0;self.recent=None
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS flow_research_issues(
                id TEXT PRIMARY KEY,study_id TEXT NOT NULL,plan_id TEXT NOT NULL,parent_start_us INTEGER NOT NULL,
                target_start_us INTEGER NOT NULL,target_end_us INTEGER NOT NULL,issued_us INTEGER NOT NULL,
                eligible INTEGER NOT NULL,predicted INTEGER NOT NULL,body BLOB NOT NULL,UNIQUE(study_id,parent_start_us));
            CREATE INDEX IF NOT EXISTS flow_issue_window ON flow_research_issues(study_id,plan_id,target_start_us);
            CREATE TABLE IF NOT EXISTS flow_research_scores(
                issue_id TEXT PRIMARY KEY,study_id TEXT NOT NULL,plan_id TEXT NOT NULL,target_start_us INTEGER NOT NULL,
                day INTEGER NOT NULL,status TEXT NOT NULL,forward INTEGER NOT NULL,correct INTEGER,control_correct INTEGER,
                frozen_correct INTEGER,loss REAL,control_loss REAL,frozen_loss REAL,confidence REAL,selected INTEGER,actual INTEGER,frequency_loss REAL);
            CREATE INDEX IF NOT EXISTS flow_score_window ON flow_research_scores(study_id,plan_id,target_start_us);
            CREATE TABLE IF NOT EXISTS flow_research_proofs(plan_id TEXT PRIMARY KEY,evaluated_us INTEGER NOT NULL,body TEXT NOT NULL);
        ''')
        if 'frequency_loss' not in {r[1] for r in self.db.execute('PRAGMA table_info(flow_research_scores)')}:
            self.db.execute('ALTER TABLE flow_research_scores ADD COLUMN frequency_loss REAL');self.db.commit()

    def refresh(self):
        pointer=self.root/'flow-current.json'
        if not pointer.is_file():return
        stamp=pointer.stat().st_mtime_ns
        if stamp==self.stamp:return
        try:
            if pointer.stat().st_size>8192:raise ValueError('Flow manifest budget')
            m=json.loads(pointer.read_text(encoding='utf-8'));directory=(self.root/m['directory']).resolve()
            if directory.parent!=self.root.resolve() or m.get('schema')!='candlex-flow-manifest-v1' or m.get('execution_eligible') is not False:
                raise ValueError('Invalid flow manifest')
            def read(name,expected,limit):
                p=(directory/name).resolve()
                if p.parent!=directory or p.stat().st_size>limit:raise ValueError('Flow artifact path/budget')
                body=p.read_bytes()
                if hashlib.sha256(body).hexdigest()!=expected:raise ValueError('Flow artifact hash mismatch')
                return body
            raw=read(m['file'],m['sha256'],256*1024)
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as source:body=source.read(1024*1024+1)
            if len(body)>1024*1024:raise ValueError('Flow expansion budget')
            bundle=validate(json.loads(body));plan=json.loads(read(m['plan_file'],m['plan_sha256'],16384))
            if (bundle['study_id']!=m['study_id'] or plan['model_id']!=bundle['study_id'] or plan['model_sha256']!=m['sha256']
                    or plan['rules']!=PROOF_RULES or plan['start_us']<=bundle['partitions']['test_end_us']
                    or plan.get('code_fingerprint')!=code_fingerprint()
                    or not plan['created_us']<plan['start_us']<plan['end_us']
                    or plan['end_us']-plan['start_us']!=30*86_400_000_000):raise ValueError('Flow proof plan mismatch')
            identity={k:v for k,v in plan.items() if k!='plan_id'}
            if digest(identity)!=plan['plan_id']:raise ValueError('Invalid proof identity')
            self.bundle=bundle;self.plan=plan;self.stamp=stamp;self.error=None;self.last_parent=None;self.current=None;self.proof=None
        except (ValueError,KeyError,TypeError,OSError,EOFError):
            self.bundle=None;self.plan=None;self.current=None;self.error='Flow study failed integrity checks; the price model continues.'

    async def update(self,rows,now,tick,price_run,database):
        from .forecast import clean_bars
        bars=clean_bars(rows,now)
        if now>=self.resolve_at:
            self.resolve(bars,now);self.resolve_at=now+15_000_000
        if self.plan and now>=self.proof_at:
            self.update_proof(now);self.proof_at=now+60_000_000
        b=self.bundle
        if not b or not bars or abs(tick-b['tick_size'])>1e-9:return
        start=now//PARENT*PARENT
        if start==self.last_parent:return
        prefix=[r for r in bars if start<=r['start_us'] and r['end_us']<=now]
        if len(prefix)!=4 or now-prefix[-1]['end_us']>45_000_000:return
        context=[r for r in bars if r['end_us']<=start][-240:];f=advanced_features(context,prefix,tick)
        if (not f or not price_run or price_run.get('study_id')!=b['price_incumbent_study_id']
                or price_run.get('parent_start_us')!=start or price_run.get('completed_minutes')!=4
                or price_run.get('input_hash')!=digest(context+prefix)):return
        existing=self.db.execute('SELECT 1 FROM flow_research_issues WHERE study_id=? AND parent_start_us=?',(b['study_id'],start)).fetchone()
        if existing:self.last_parent=start;return
        venue=sum(r['volume'] for r in prefix) if all(r.get('volume') is not None for r in prefix) else None
        try:flow=await asyncio.to_thread(read_flow,database,start,f['prefix_end_us'],venue)
        except (OSError,sqlite3.Error,ValueError,TimeoutError):
            flow={'eligible':False,'reasons':['flow_reader_unavailable'],'values':[0.]*len(FLOW_NAMES),
                'cutoff_us':f['prefix_end_us'],'identity_verified':False,'basis':'Flow reader unavailable; no value inferred.'}
        issued=self.clock()
        if issued>=start+PARENT:return  # The next candle must still be unopened.
        x=f['values']+flow['values'];predicted=bool(flow['eligible'])
        drift=sum(v<lo or v>hi for v,lo,hi in zip(x,b['feature_low'],b['feature_high']))
        if drift>8:
            predicted=False;flow['reasons']=list(flow['reasons'])+['feature_drift']
        run={'id':digest([b['study_id'],start]),'study_id':b['study_id'],'plan_id':self.plan['plan_id'],
            'instrument':'delta:PAXGUSD','timeframe':'5m','parent_start_us':start,'as_of_us':f['prefix_end_us'],
            'issued_us':issued,'target_start_us':start+PARENT,'target_end_us':start+2*PARENT,
            'valid_until_us':start+PARENT,'features':x,'price_issue_id':price_run['id'],
            'price_input_last_received_us':price_run['input_last_received_us'],'data_quality':{k:v for k,v in flow.items() if k!='values'},
            'frozen_probabilities':price_run['targets']['next']['probabilities'],'eligible':bool(flow['eligible']),
            'frequency_baseline':b['frequency_baseline'],
            'predicted':predicted,'tick_size':tick,'execution_eligible':False}
        if predicted:
            for key,width in (('candidate',len(FEATURE_NAMES)),('control',len(PRICE_NAMES))):
                h=b['heads'][key];run[key+'_probabilities']=named(calibrated(portable_predict(h['model'],x[:width]),h['temperature']))
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO flow_research_issues VALUES(?,?,?,?,?,?,?,?,?,?)',
                (run['id'],b['study_id'],self.plan['plan_id'],start,start+PARENT,start+2*PARENT,issued,
                 int(run['eligible']),int(predicted),gzip.compress(canonical(run).encode(),compresslevel=3)))
        self.current=run;self.quality=run['data_quality'];self.last_parent=start

    def resolve(self,bars,now):
        rows=self.db.execute('''SELECT i.body FROM flow_research_issues i LEFT JOIN flow_research_scores s ON s.issue_id=i.id
            WHERE i.predicted=1 AND s.issue_id IS NULL AND i.target_end_us<=? ORDER BY i.target_end_us LIMIT 80''',(now-30_000_000,)).fetchall()
        by_start={r['start_us']:r for r in bars}
        for row in rows:
            r=json.loads(gzip.decompress(row[0]));start=r['target_start_us'];end=r['target_end_us']
            minutes=[by_start.get(s) for s in range(start,end,MINUTE)]
            known=all(m and m['end_us']==s+MINUTE for s,m in zip(range(start,end,MINUTE),minutes))
            if not known and now<end+10*MINUTE:continue
            forward=int(r['issued_us']>=self.started_us and r['issued_us']<start and r['as_of_us']<start
                and r['price_input_last_received_us']<=r['issued_us'])
            values=[r['id'],r['study_id'],r['plan_id'],start,start//86_400_000_000,
                'resolved' if known else 'unknown_gap',forward]+[None]*10
            if known:
                actual=label(minutes[-1]['close']-minutes[0]['open'],r['tick_size'])
                ps=[[r[key][side] for side in ('down','flat','up')] for key in ('candidate_probabilities','control_probabilities','frozen_probabilities')]
                predictions=[max(range(3),key=p.__getitem__) for p in ps]
                correct=[int(p==actual) for p in predictions]
                losses=[sum((v-int(k==actual))**2 for k,v in enumerate(p)) for p in ps]
                confidence=max(ps[0]);selected=int(predictions[0]!=1 and confidence>=PROOF_RULES['confidence_threshold'])
                frequency_loss=sum((v-int(k==actual))**2 for k,v in enumerate(r['frequency_baseline']))
                values[7:]=correct+losses+[confidence,selected,actual,frequency_loss]
            with self.db:self.db.execute('INSERT OR IGNORE INTO flow_research_scores VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',values)

    def update_proof(self,now):
        if not self.plan:return
        plan=self.plan
        recent=self.db.execute('''SELECT COUNT(*) n,AVG(loss) loss,AVG(control_loss) control_loss,AVG(frozen_loss) frozen_loss,AVG(frequency_loss) frequency_loss
            FROM (SELECT loss,control_loss,frozen_loss,frequency_loss FROM flow_research_scores
            WHERE study_id=? AND plan_id=? AND status='resolved' AND forward=1 ORDER BY target_start_us DESC LIMIT 200)''',
            (plan['model_id'],plan['plan_id'])).fetchone()
        self.recent=dict(recent)
        saved=self.db.execute('SELECT body FROM flow_research_proofs WHERE plan_id=?',(plan['plan_id'],)).fetchone()
        if saved:
            self.proof=json.loads(saved[0]);return
        args=(plan['model_id'],plan['plan_id'],plan['start_us'],plan['end_us']-PARENT)
        rows=self.db.execute('''SELECT day,COUNT(*) n,SUM(selected) selected,SUM(selected*correct) selected_hits,
            SUM(control_loss-loss) loss_gain_control,SUM(frozen_loss-loss) loss_gain_frozen,
            SUM(frequency_loss-loss) loss_gain_frequency,
            SUM(selected*(correct-control_correct)) hit_gain_control,SUM(selected*(correct-frozen_correct)) hit_gain_frozen
            FROM flow_research_scores WHERE study_id=? AND plan_id=? AND target_start_us>=? AND target_start_us<=?
            AND status='resolved' AND forward=1 AND frequency_loss IS NOT NULL GROUP BY day''',args).fetchall()
        daily=[dict(r) for r in rows]
        predicted=self.db.execute('''SELECT COUNT(*) FROM flow_research_issues WHERE study_id=? AND plan_id=?
            AND target_start_us>=? AND target_start_us<=? AND predicted=1''',args).fetchone()[0]
        resolved=sum(r['n'] for r in daily)
        possible=max(0,(min(now,plan['end_us'])-plan['start_us'])//PARENT)
        coverage={'possible':possible,'eligible':predicted,'unknown':max(0,predicted-resolved)}
        bins=[dict(r) for r in self.db.execute('''SELECT CAST(confidence*10 AS INTEGER) bucket,
            SUM(confidence) probability_sum,SUM(correct) hits FROM flow_research_scores
            WHERE study_id=? AND plan_id=? AND target_start_us>=? AND target_start_us<=?
            AND status='resolved' AND forward=1 AND selected=1 GROUP BY bucket''',args)]
        # Let final candle receipts settle before permanently assessing the fixed window.
        check_now=min(now,plan['end_us']-1) if now<plan['end_us']+10*MINUTE else now
        self.proof=evaluate(plan,daily,coverage,bins,check_now);self.proof['coverage']=coverage
        if now>=plan['end_us']+10*MINUTE:
            with self.db:self.db.execute('INSERT OR IGNORE INTO flow_research_proofs VALUES(?,?,?)',(plan['plan_id'],now,canonical(self.proof)))

    def snapshot(self,instrument,frame,now):
        if instrument!='delta:PAXGUSD' or frame!='5m':return {'status':'unsupported','execution_eligible':False}
        proof=copy.deepcopy(self.proof)
        if proof and proof.get('supported') and now>=proof['valid_until_us']:
            proof.update(status='expired',supported=False)
        if (proof and proof.get('supported') and self.recent and self.recent['n']>=200
                and self.recent['frequency_loss'] is not None
                and self.recent['loss']>=min(self.recent['control_loss'],self.recent['frozen_loss'],self.recent['frequency_loss'])):
            proof.update(status='recent_deterioration',supported=False)
        out={'status':'collecting' if self.bundle else 'unavailable','execution_eligible':False,
            'message':self.error or 'Flow challenger stays separate until the registered forward test passes.',
            'directional_proof':proof,'data_quality':copy.deepcopy(self.quality)}
        r=self.current
        if r and r['valid_until_us']>now and r['predicted']:
            out.update(status='experimental',study_id=r['study_id'],plan_id=r['plan_id'],id=r['id'],
                parent_start_us=r['parent_start_us'],as_of_us=r['as_of_us'],issued_us=r['issued_us'],
                target_start_us=r['target_start_us'],target_end_us=r['target_end_us'],valid_until_us=r['valid_until_us'],
                probabilities=copy.deepcopy(r['candidate_probabilities']),input_last_received_us=r['price_input_last_received_us'])
        return out
