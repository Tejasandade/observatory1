"""One frozen closed-structure challenger; no active model pointer changes."""
import hashlib
import json
import os
from pathlib import Path

for _key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_key] = '1'

from . import activity_candle_study as base
from .structure_candle_model import VERSION, FEATURE_NAMES, features
from .models import canonical, now_us

CONFIG = {**base.CONFIG, 'version': VERSION, 'feature_names': FEATURE_NAMES,
    'structure_contract': 'Confirmed 2-left/2-right pivots on closed 5m/15m; closes break levels, wicks sweep; causal three-bar gaps. Prefix only measures distances.',
    'scope': 'One architecture and existing fixed partitions; inspected development history, not independent confirmation',
    'deployment': 'Never activate from this script; require original gates and independent validation'}
CONTROL = Path('data/forecast-activity/405e8c03be51b40e1280/predictions.npz')


def main():
    import numpy as np
    import psutil
    from threadpoolctl import threadpool_limits
    from .forecast_error_analysis import paired_day_interval
    if os.name == 'nt': psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    if psutil.virtual_memory().available < 400*1024**2:
        raise RuntimeError('Require 400 MB available for bounded research')
    names = ('structure_candle_model.py', 'structure_candle_study.py', 'activity_candle_study.py',
             'activity_candle_model.py', 'trajectory_forecast.py', 'delta_research_targets.py',
             'advanced_minute_features.py')
    plan = dict(config=CONFIG, sources={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in names},
                activity_control_sha256=hashlib.sha256(CONTROL.read_bytes()).hexdigest())
    identifier = hashlib.sha256(canonical(plan).encode()).hexdigest()[:20]
    directory = Path('data/forecast-activity')/('structure-'+identifier)
    directory.mkdir(parents=True, exist_ok=True)
    pp = directory/'plan.json'
    if pp.exists():
        old = json.loads(pp.read_text()); old.pop('registered_us', None)
        if old != plan: raise ValueError('Frozen candidate changed')
    else: pp.write_text(canonical({**plan, 'registered_us':now_us()}), encoding='utf-8')
    if (directory/'report.json').exists(): raise ValueError('Do not overwrite a completed experiment')
    print(canonical(dict(stage='registered', directory=str(directory))), flush=True)
    # Process-local bindings reuse unchanged fit/calibration/target/scoring logic.
    base.CONFIG = CONFIG; base.FEATURE_NAMES = FEATURE_NAMES; base.VERSION = VERSION; base.features = features
    with threadpool_limits(limits=1):
        rows, audit = base.read_rows(); data = base.dataset(rows); del rows
        print(canonical(dict(stage='dataset', prefixes=len(data['x']), features=len(FEATURE_NAMES))), flush=True)
        report = base.train(data, directory)
    predictions = np.load(directory/'predictions.npz'); control = np.load(CONTROL)
    if not all(np.array_equal(predictions[k], control[k]) for k in ('origins','phases','targets')):
        raise ValueError('Unmatched activity-control target grid')
    ablation = {}
    for name, column in (('forming',0), ('next',1)):
        entries = {}
        for phase in CONFIG['phases']:
            ids = np.flatnonzero(predictions['phases'] == phase)
            y = predictions['targets'][ids, column]; p = predictions[name][ids]; b = control[name][ids]
            times = predictions['origins'][ids]
            hit = (p.argmax(axis=1)==y).astype(float)-(b.argmax(axis=1)==y)
            loss = ((b-np.eye(3)[y])**2).sum(axis=1)-((p-np.eye(3)[y])**2).sum(axis=1)
            entries[str(phase)] = dict(candidate=base.metric(p,y), activity_control=base.metric(b,y),
                accuracy_gain_interval=paired_day_interval(hit,times), brier_gain_interval=paired_day_interval(loss,times))
        ablation[name] = entries
    report.update(study_id=identifier, sources=audit, structure_ablation=ablation, peak_rss_bytes=psutil.Process().memory_info().peak_wset if os.name=='nt' else psutil.Process().memory_info().rss,
                  reliability_established=False, active_model_changed=False)
    (directory/'report.json').write_text(canonical(report), encoding='utf-8')
    print(canonical(dict(stage='complete',directory=str(directory),next=ablation['next'])), flush=True)


if __name__ == '__main__': main()
