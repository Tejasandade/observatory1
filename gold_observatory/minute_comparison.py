"""Compare frozen numeric minute models on a later, separate candle cache."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path

for _name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_name] = '1'

from .models import canonical


def numeric_probabilities(model, x, keys):
    """Vectorized equivalent of portable_predict for offline comparisons only."""
    import numpy as np
    kind = model['kind']
    if kind=='prefix_frequency': return np.asarray(model['table'])[keys]
    if kind=='prior': return np.tile(model['probabilities'], (len(x), 1))
    if kind=='ensemble':
        return sum(w*numeric_probabilities(m, x, keys) for w, m in zip(model['weights'], model['members']))
    if kind=='subset': return numeric_probabilities(model['model'], x[:, model['indices']], keys)
    size = len(model.get('mean', x[0]))
    z = (x[:, :size]-np.asarray(model.get('mean', np.zeros(size))))/np.maximum(model.get('scale', np.ones(size)), 1e-12)
    if kind=='logistic':
        logits = z @ np.asarray(model['coefficients']).T + np.asarray(model['intercepts'])
    elif kind=='trees':
        logits = np.tile(model['baseline'], (len(x), 1)).astype(float)
        for stage in model['stages']:
            for column, nodes in enumerate(stage):
                ns = np.asarray(nodes); index = np.zeros(len(x), dtype=int); active = np.ones(len(x), dtype=bool)
                for _ in range(32):
                    current = ns[index]; leaf = current[:, 5].astype(bool) & active
                    logits[leaf, column] += current[leaf, 0]; active[leaf] = False
                    if not active.any(): break
                    ids = np.flatnonzero(active); n = current[ids]
                    index[ids] = np.where(z[ids, n[:, 1].astype(int)]<=n[:, 2], n[:, 3], n[:, 4]).astype(int)
                else: raise ValueError('Invalid numeric tree depth')
    else: raise ValueError('Unsupported comparison model')
    if logits.shape[1]==1:
        up = 1/(1+np.exp(-np.clip(logits[:, 0], -700, 700))); raw = np.column_stack([1-up, up])
    else:
        raw = np.exp(logits-logits.max(axis=1, keepdims=True)); raw /= raw.sum(axis=1, keepdims=True)
    p = np.zeros((len(x), 3)); p[:, model['classes']] = raw
    return p


def accuracy_interval(p, b, y, origins):
    import numpy as np
    diff = (p.argmax(axis=1)==y).astype(float)-(b.argmax(axis=1)==y)
    day = origins//86_400_000_000; unique = np.unique(day)
    sums = np.asarray([diff[day==d].sum() for d in unique]); counts = np.asarray([(day==d).sum() for d in unique])
    rng = np.random.default_rng(23); draw = rng.integers(0, len(unique), size=(500, len(unique)))
    return np.quantile(sums[draw].sum(axis=1)/counts[draw].sum(axis=1), [.025, .975]).tolist()


def compare(challenger, incumbent, data):
    import numpy as np
    from .forecast_study import temperature
    from .advanced_minute_study import phase_report
    from .research_features import portable_predict
    result = {}; ids = np.arange(len(data['x']))
    for column, name in enumerate(('forming', 'next')):
        h = challenger['heads'][name]; old = incumbent['heads'][name]
        x = data['x']; keys = data['keys']; y = data['targets'][:, column]
        raw = numeric_probabilities(h['model'], x, keys)
        if h['model']['kind']!='prefix_frequency' and not np.allclose(raw[:16],
                [portable_predict(h['model'], row) for row in x[:16]], atol=1e-8):
            raise ValueError('Offline numeric comparison differs from portable model')
        p = temperature(raw, h['temperature'])
        prior = temperature(numeric_probabilities(old['model'], x[:, :24], keys), old['temperature'])
        baseline = temperature(np.asarray(h['baseline_table'])[keys], h['baseline_temperature'])
        candidate = phase_report(p, y, data, ids, prior)
        conditional = phase_report(p, y, data, ids, baseline)
        for phase in (1, 2, 3, 4):
            mask = data['phases']==phase; r = candidate[str(phase)]
            r['accuracy_improvement_interval95'] = accuracy_interval(p[mask], prior[mask], y[mask], data['origins'][mask])
            r['conditional_baseline_brier'] = conditional[str(phase)]['baseline_brier']
            r['conditional_baseline_accuracy'] = conditional[str(phase)]['baseline_accuracy']
            r['conditional_improvement_interval95'] = conditional[str(phase)]['improvement_interval95']
            # A comparison is evidence, not authority to activate trading.
            r['replacement_supported'] = bool(r['origins']>=500 and r['test_days']>=7
                and r['improvement_interval95'][0]>0 and r['accuracy_improvement_interval95'][0]>0)
        result[name] = candidate
    return {'schema': 'candlex-minute-comparison-v1', 'challenger': challenger['study_id'], 'incumbent': incumbent['study_id'],
        'origins_per_phase': int(len(ids)//4), 'heads': result, 'execution_eligible': False,
        'first_origin_us': int(data['origins'].min()), 'last_label_end_us': int(data['label_ends'].max()),
        'limitations': ['Final downloaded revisions, not receipt-time replay',
            'Later dates not used to fit or calibrate these frozen candidates; related 5m outcomes inspected in earlier work',
            'Forming and next candles are separate targets; path and profitability not established']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--challenger', required=True); p.add_argument('--incumbent', required=True)
    p.add_argument('--cache', required=True); p.add_argument('--output', required=True); args = p.parse_args()
    challenger = json.loads(gzip.decompress(Path(args.challenger).read_bytes()))
    incumbent = json.loads(gzip.decompress(Path(args.incumbent).read_bytes()))
    from .minute_study import read_minutes
    from .advanced_minute_study import dataset
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=1):
        rows, audit = read_minutes(args.cache)
        if int(rows[0]['start_us'])<=max(challenger['partitions']['test_end_us'], incumbent['partitions']['test_end_us']):
            raise ValueError('Later evaluation must follow both frozen final tests')
        data = dataset(rows, challenger['tick_size']); result = compare(challenger, incumbent, data)
    result.update(audit=audit, model_hashes={k: hashlib.sha256(Path(v).read_bytes()).hexdigest()
        for k, v in (('challenger', args.challenger), ('incumbent', args.incumbent))})
    Path(args.output).write_text(canonical(result), encoding='utf-8')
    print(canonical({**{k: result[k] for k in ('challenger', 'incumbent', 'origins_per_phase')},
        'heads': {name: {phase: {k: r[k] for k in ('accuracy', 'baseline_accuracy', 'brier', 'baseline_brier',
            'accuracy_improvement_interval95', 'replacement_supported')} for phase, r in phases.items()} for name, phases in result['heads'].items()}}))


if __name__=='__main__': main()
