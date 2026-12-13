"""Small numeric minute-prefix shadow forecasts and immutable forward checks."""
import copy
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

from .minute_features import FEATURE_NAMES, MINUTE, PARENT, prefix_features
from .advanced_minute_features import FEATURE_NAMES as ADVANCED_NAMES, CONTEXT, advanced_features
from .models import canonical, digest
from .research_features import calibrated, label, portable_predict


def named(p):
    return dict(zip(('down','flat','up'),p))


def validate(bundle):
    advanced=bundle.get('schema')=='candlex-minute-v2'
    names=ADVANCED_NAMES if advanced else FEATURE_NAMES
    if (bundle.get('schema') not in ('candlex-minute-v1','candlex-minute-v2') or bundle.get('feature_names')!=names
            or bundle.get('instrument')!='delta:PAXGUSD' or bundle.get('timeframe')!='5m'
            or bundle.get('execution_eligible') is not False or bundle.get('promotion_status')!='shadow_only'):
        raise ValueError('Invalid minute model contract')
    if advanced and (bundle.get('version')!='minute-multiscale-v2' or bundle.get('context_minutes')!=CONTEXT):
        raise ValueError('Invalid advanced feature version')
    def finite(v):
        if isinstance(v,dict):
            for value in v.values():finite(value)
        elif isinstance(v,list):
            for value in v:finite(value)
        elif isinstance(v,(int,float)) and not math.isfinite(v):raise ValueError('Invalid numeric value')
    finite(bundle)
    def probability(p):
        if len(p)!=3 or any(v<0 or v>1 for v in p) or abs(sum(p)-1)>1e-6:
            raise ValueError('Invalid probabilities')
    for name in ('feature_low','feature_high'):
        if len(bundle[name])!=len(names):raise ValueError('Invalid feature dimensions')
    def classifier(model,depth=0):
        kind=model['kind']
        if kind=='prefix_frequency':
            if len(model['table'])!=12:raise ValueError('Invalid prefix table')
            for p in model['table']:probability(p)
        elif kind=='prior':probability(model['probabilities'])
        elif kind=='ensemble' and advanced:
            if (depth>=2 or not 1<=len(model['members'])<=3 or len(model['weights'])!=len(model['members'])
                    or any(w<0 or w>1 for w in model['weights']) or abs(sum(model['weights'])-1)>1e-6):
                raise ValueError('Invalid minute ensemble')
            for member in model['members']:classifier(member,depth+1)
        elif kind in ('logistic','trees'):
            classes=model['classes']
            if not classes or len(set(classes))!=len(classes) or any(c not in (0,1,2) for c in classes):
                raise ValueError('Invalid minute classes')
            outputs=1 if len(classes)==2 else len(classes)
            if kind=='logistic':
                if (len(model['mean'])!=len(names) or len(model['scale'])!=len(names)
                        or any(v<=0 for v in model['scale']) or len(model['intercepts'])!=outputs
                        or len(model['coefficients'])!=outputs or any(len(r)!=len(names) for r in model['coefficients'])):
                    raise ValueError('Invalid minute classifier')
            else:
                if not advanced or len(model['baseline'])!=outputs or not 1<=len(model['stages'])<=128:
                    raise ValueError('Invalid minute trees')
                for stage in model['stages']:
                    if len(stage)!=outputs:raise ValueError('Invalid tree outputs')
                    for nodes in stage:
                        if not 1<=len(nodes)<=31:raise ValueError('Invalid tree budget')
                        def walk(index,path):
                            if index in path or len(path)>=32 or not isinstance(index,int) or not 0<=index<len(nodes):
                                raise ValueError('Invalid tree path')
                            node=nodes[index]
                            if len(node)!=6 or not isinstance(node[5],bool):raise ValueError('Invalid tree node')
                            if node[5]:return
                            if not isinstance(node[1],int) or not 0<=node[1]<len(names):raise ValueError('Invalid tree feature')
                            walk(node[3],path|{index});walk(node[4],path|{index})
                        walk(0,set())
        else:raise ValueError('Unsupported minute predictor')
    for name in ('forming','next'):
        h=bundle['heads'][name];model=h['model'];kind=model['kind']
        if not .1<=h['temperature']<=10 or not .1<=h['baseline_temperature']<=10:
            raise ValueError('Invalid calibration')
        if len(h['baseline_table'])!=12:raise ValueError('Invalid prefix baseline')
        for p in h['baseline_table']:probability(p)
        probability(h['frequency_baseline'])
        classifier(model)
    p=bundle['partitions']
    if not p['trained_through_us']<p['calibrated_through_us']<p['test_start_us']<p['test_end_us']:
        raise ValueError('Invalid chronological provenance')
    return bundle


class MinuteForecast:
    def __init__(self,store,started_us,root='data/forecast-research'):
        self.db=store.db;self.started_us=started_us;self.root=Path(root)
        self.bundle=None;self.stamp=None;self.error=None;self.current=None;self.last_key=None
        self.quality={};self.latest_minute=None;self.incumbent=None
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS minute_forecasts(
                seq INTEGER PRIMARY KEY,id TEXT UNIQUE NOT NULL,study_id TEXT NOT NULL,
                parent_start_us INTEGER NOT NULL,phase INTEGER NOT NULL,issued_us INTEGER NOT NULL,
                body BLOB NOT NULL,UNIQUE(study_id,parent_start_us,phase));
            CREATE TABLE IF NOT EXISTS minute_forecast_outcomes(
                seq INTEGER PRIMARY KEY,run_id TEXT NOT NULL,target TEXT NOT NULL,end_us INTEGER NOT NULL,
                status TEXT NOT NULL,body BLOB NOT NULL,UNIQUE(run_id,target));
            CREATE INDEX IF NOT EXISTS minute_parent ON minute_forecasts(parent_start_us);
        ''')

    def refresh(self):
        pointer=self.root/'minute-current.json'
        if not pointer.is_file():return
        stamp=pointer.stat().st_mtime_ns
        if stamp==self.stamp:return
        try:
            if pointer.stat().st_size>8192:raise ValueError('Manifest budget exceeded')
            m=json.loads(pointer.read_text(encoding='utf-8'))
            directory=(self.root/m['directory']).resolve();path=(directory/m['file']).resolve()
            if (m.get('schema') not in ('candlex-minute-v1','candlex-minute-v2') or m.get('execution_eligible') is not False
                    or directory.parent!=self.root.resolve() or path.parent!=directory or path.stat().st_size>256*1024):
                raise ValueError('Invalid minute artifact')
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=m['sha256']:raise ValueError('Minute artifact hash mismatch')
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as source:body=source.read(1024*1024+1)
            if len(body)>1024*1024:raise ValueError('Minute artifact expansion budget exceeded')
            bundle=validate(json.loads(body))
            if bundle['study_id']!=m['study_id'] or bundle['schema']!=m['schema']:raise ValueError('Minute artifact identity mismatch')
            incumbent=None
            if m.get('incumbent'):
                ref=m['incumbent'];old_dir=(self.root/ref['directory']).resolve();old_path=(old_dir/ref['file']).resolve()
                if old_dir.parent!=self.root.resolve() or old_path.parent!=old_dir or old_path.stat().st_size>256*1024:
                    raise ValueError('Invalid incumbent path')
                raw_old=old_path.read_bytes()
                if hashlib.sha256(raw_old).hexdigest()!=ref['sha256']:raise ValueError('Invalid incumbent hash')
                with gzip.GzipFile(fileobj=io.BytesIO(raw_old)) as source:old_body=source.read(1024*1024+1)
                if len(old_body)>1024*1024:raise ValueError('Incumbent expansion budget exceeded')
                incumbent=validate(json.loads(old_body))
                if incumbent['schema']!='candlex-minute-v1' or incumbent['study_id']!=ref['study_id']:
                    raise ValueError('Invalid paired incumbent')
            self.bundle=bundle;self.incumbent=incumbent;self.stamp=stamp;self.error=None;self.current=None;self.last_key=None;self.latest_minute=None
        except (OSError,ValueError,KeyError,TypeError):
            self.bundle=None;self.incumbent=None;self.current=None;self.error='Minute model failed integrity checks.'

    def update(self,rows,now,tick):
        from .forecast import clean_bars
        bars=clean_bars(rows,now)
        if not bars:return
        latest=bars[-1]['end_us']
        if latest==self.latest_minute:return
        self.latest_minute=latest
        self.resolve(bars,now)
        bundle=self.bundle
        if not bundle or not math.isfinite(tick) or abs(tick-bundle['tick_size'])>1e-9:
            self.current=None
            return
        start=now//PARENT*PARENT;prefix=[b for b in bars if start<=b['start_us'] and b['end_us']<=now]
        advanced=bundle['schema']=='candlex-minute-v2'
        context=[b for b in bars if b['end_us']<=start][-(CONTEXT if advanced else 60):]
        f=(advanced_features if advanced else prefix_features)(context,prefix,tick)
        if not f or now-f['prefix_end_us']>45_000_000:return
        if not bundle['partitions']['test_end_us']<now or now-bundle['partitions']['test_end_us']>120*86_400_000_000:return
        if sum(v<lo or v>hi for v,lo,hi in zip(f['values'],bundle['feature_low'],bundle['feature_high']))>6:return
        key=(bundle['study_id'],start,f['completed_minutes'])
        if key==self.last_key:return
        targets={}
        for index,name in enumerate(('forming','next')):
            head=bundle['heads'][name];model=head['model']
            raw=model['table'][f['baseline_key']] if model['kind']=='prefix_frequency' else portable_predict(model,f['values'])
            p=calibrated(raw,head['temperature'])
            targets[name]={'start_us':start+index*PARENT,'end_us':start+(index+1)*PARENT,
                'probabilities':named(p),'baseline':named(calibrated(head['baseline_table'][f['baseline_key']],head['baseline_temperature'])),
                'frequency_baseline':named(head['frequency_baseline']),
                'evidence':head['phases'][str(f['completed_minutes'])]}
            if self.incumbent:
                old=self.incumbent['heads'][name];old_model=old['model']
                old_raw=old_model['table'][f['baseline_key']] if old_model['kind']=='prefix_frequency' else portable_predict(old_model,f['values'][:len(FEATURE_NAMES)])
                targets[name]['incumbent_probabilities']=named(calibrated(old_raw,old['temperature']))
        version=bundle.get('version','minute-prefix-v1')
        run={'id':digest([version,*key]),'study_id':bundle['study_id'],'model_version':version+':'+bundle['study_id'],
            'status':'experimental','instrument':'delta:PAXGUSD','timeframe':'5m','issued_us':now,
            'parent_start_us':start,'completed_minutes':f['completed_minutes'],'as_of_us':f['prefix_end_us'],
            'input_last_received_us':max(b['received_us'] for b in context+prefix),
            'input_hash':digest(context+prefix),'mark':f['mark'],'tick_size':tick,'targets':targets,
            'valid_until_us':min(f['prefix_end_us']+90_000_000,start+PARENT),
            'basis':bundle['availability'],'feature_count':len(bundle['feature_names']),
            'context_minutes':CONTEXT if advanced else 60,'incumbent_study_id':self.incumbent['study_id'] if self.incumbent else None,
            'model_kinds':{name:h['selected'] for name,h in bundle['heads'].items() if 'selected' in h},'execution_eligible':False}
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO minute_forecasts(id,study_id,parent_start_us,phase,issued_us,body) VALUES(?,?,?,?,?,?)',
                (run['id'],bundle['study_id'],start,f['completed_minutes'],now,gzip.compress(canonical(run).encode(),compresslevel=3)))
        row=self.db.execute('SELECT body FROM minute_forecasts WHERE id=?',(run['id'],)).fetchone()
        self.current=json.loads(gzip.decompress(row[0]));self.last_key=key

    def resolve(self,bars,now):
        rows=self.db.execute('SELECT f.body FROM minute_forecasts f WHERE f.parent_start_us>=? AND (SELECT COUNT(*) FROM minute_forecast_outcomes o WHERE o.run_id=f.id)<2 ORDER BY f.seq DESC LIMIT 80',(now-86_400_000_000,)).fetchall()
        by_start={b['start_us']:b for b in bars};changed=False
        for row in rows:
            run=json.loads(gzip.decompress(row[0]))
            done={r[0] for r in self.db.execute('SELECT target FROM minute_forecast_outcomes WHERE run_id=?',(run['id'],))}
            for name,target in run['targets'].items():
                if name in done or now<target['end_us']+30_000_000:continue
                minutes=[by_start.get(s) for s in range(target['start_us'],target['end_us'],MINUTE)]
                known=all(b and b['end_us']==s+MINUTE for b,s in zip(minutes,range(target['start_us'],target['end_us'],MINUTE)))
                if not known and now<target['end_us']+10*MINUTE:continue
                out={'phase':run['completed_minutes'],'study_id':run['study_id'],'target':name,'status':'unknown_gap',
                    'observation_mode':'after_restart_reconstruction' if run['issued_us']<self.started_us else 'forward',
                    'issued_us':run['issued_us'],'end_us':target['end_us']}
                if known:
                    actual=('down','flat','up')[label(minutes[-1]['close']-minutes[0]['open'],run['tick_size'])]
                    p=target['probabilities'];pred=max(p,key=p.get)
                    loss=lambda probabilities:sum((probabilities[k]-int(k==actual))**2 for k in p)
                    out.update(status='resolved',actual=actual,predicted=pred,correct=pred==actual,
                        brier=loss(p),baseline_brier=loss(target['baseline']),frequency_brier=loss(target['frequency_baseline']),
                        probability=p[pred],selected=pred!='flat' and p[pred]>=.7)
                    if target.get('incumbent_probabilities'):
                        old=target['incumbent_probabilities']
                        out.update(incumbent_brier=loss(old),incumbent_correct=max(old,key=old.get)==actual,
                            incumbent_study_id=run.get('incumbent_study_id'))
                with self.db:
                    self.db.execute('INSERT OR IGNORE INTO minute_forecast_outcomes(run_id,target,end_us,status,body) VALUES(?,?,?,?,?)',
                        (run['id'],name,target['end_us'],out['status'],gzip.compress(canonical(out).encode(),compresslevel=3)))
                changed=True
        if changed or not self.quality:self.summarize()

    def summarize(self):
        rows=[json.loads(gzip.decompress(r[0])) for r in self.db.execute('SELECT body FROM minute_forecast_outcomes ORDER BY seq DESC LIMIT 2400')]
        groups={}
        for r in rows:
            if r['status']!='resolved' or r['observation_mode']!='forward':continue
            groups.setdefault((r['study_id'],r['target'],r['phase']),[]).append(r)
        items=[]
        for (study,target,phase),values in sorted(groups.items()):
            selected=[r for r in values if r['selected']];mean=lambda field:sum(r[field] for r in values)/len(values)
            items.append({'study_id':study,'target':target,'phase':phase,'count':len(values),'accuracy':mean('correct'),
                'brier':mean('brier'),'baseline_brier':mean('baseline_brier'),'calls':len(selected),
                'call_coverage':len(selected)/len(values),'call_accuracy':sum(r['correct'] for r in selected)/len(selected) if selected else None})
            paired=[r for r in values if 'incumbent_brier' in r]
            if paired:
                items[-1]['paired_incumbent']={'count':len(paired),
                    'brier':sum(r['incumbent_brier'] for r in paired)/len(paired),
                    'accuracy':sum(r['incumbent_correct'] for r in paired)/len(paired),
                    'candidate_brier':sum(r['brier'] for r in paired)/len(paired),
                    'candidate_accuracy':sum(r['correct'] for r in paired)/len(paired)}
        self.quality={'items':items,'unknown':sum(r['status']=='unknown_gap' for r in rows),
            'restart_excluded':sum(r['observation_mode']!='forward' for r in rows),'basis':'Frozen minute checkpoints. Phases of one parent candle are dependent; no profit estimate.'}

    def snapshot(self,instrument,frame,now):
        if instrument!='delta:PAXGUSD' or frame!='5m':return {'status':'unsupported','message':'Minute model currently supports PAXG 5m.','execution_eligible':False}
        if self.error:return {'status':'paused','message':self.error,'execution_eligible':False}
        result=copy.deepcopy(self.current)
        if not result or now>=result['valid_until_us']:
            context=CONTEXT if self.bundle and self.bundle['schema']=='candlex-minute-v2' else 60
            result={'status':'waiting','message':f'Waiting for {context} contiguous minutes of context and a fresh completed minute inside this 5m candle.','execution_eligible':False}
        result['forward_quality']=copy.deepcopy(self.quality);result['server_us']=now
        return result
