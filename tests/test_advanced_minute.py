import copy

import numpy as np
import pytest

from gold_observatory.advanced_minute_features import FEATURE_NAMES, advanced_features
from gold_observatory.advanced_minute_study import dataset, vectors
from gold_observatory.forecast_study import classifier, export_model, partition, probabilities
from gold_observatory.minute_comparison import numeric_probabilities
from gold_observatory.minute_features import prefix_features
from tests.test_minute_forecast import minutes
from tests.test_minute_forecast import model_for


def array(rows):
    dtype = [(k, 'i8' if k.endswith('_us') else 'f8') for k in ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume')]
    return np.asarray([tuple(float('nan') if r[k] is None else r[k] for k, _ in dtype) for r in rows], dtype=dtype)


def test_advanced_features_causal_and_batched_parity_with_missing_volume():
    rows = minutes(400); rows[100]['volume'] = None; rows[241]['volume'] = None
    a = array(rows); context = a[:240][None, :]; future = a[240:250][None, :]
    for phase in (1, 2, 3, 4):
        f = advanced_features(rows[:240], rows[240:240+phase], .01)
        assert len(f['values'])==len(FEATURE_NAMES)==65
        assert np.isfinite(f['values']).all()
        assert f['values'][:24]==prefix_features(rows[:240], rows[240:240+phase], .01)['values']
        assert np.allclose(vectors(context, future, phase, .01)[0], f['values'], atol=1e-9)
        changed = copy.deepcopy(rows)
        for r in changed[240+phase:]: r['close'] += 1000
        assert advanced_features(changed[:240], changed[240:240+phase], .01)==f
    assert advanced_features(rows[:239], rows[240:241], .01) is None
    rows[80]['end_us'] += 1
    assert advanced_features(rows[:240], rows[240:241], .01) is None


def test_grouped_dataset_purges_targets_and_excludes_gaps():
    a = array(minutes(2400)); original = dataset(a, .01)
    train, cal = partition(original, .65, .8); _, test = partition(original, .8, 1.)
    assert original['label_ends'][train].max()<original['origins'][cal].min()
    assert original['label_ends'][cal].max()<original['origins'][test].min()
    assert all(sum(original['origins']==s)==4 for s in np.unique(original['origins']))
    gapped = dataset(np.delete(a, 800), .01)
    assert len(gapped['x'])<len(original['x'])
    assert gapped['skipped_origins']>0


@pytest.mark.parametrize('kind', ['logistic', 'trees', 'ensemble'])
def test_numeric_comparison_matches_native_and_portable(kind):
    from threadpoolctl import threadpool_limits
    rng = np.random.default_rng(5); x = rng.normal(size=(500, 65))
    y = np.where(x[:, 0]*x[:, 1]>.3, 2, np.where(x[:, 0]<-.5, 0, 1))
    with threadpool_limits(limits=1):
        model = classifier(kind, x, y)
        actual = numeric_probabilities(export_model(model), x, np.zeros(500, dtype=int))
        assert np.allclose(actual, probabilities(model, x), atol=1e-8)


def advanced_bundle(rows):
    bundle = model_for(rows)
    bundle.update(schema='candlex-minute-v2', version='minute-multiscale-v2', study_id='advanced-fixture',
        context_minutes=240, feature_names=FEATURE_NAMES, feature_low=[-100.]*65, feature_high=[100.]*65)
    return bundle


def test_runtime_keeps_versioned_checkpoints_and_paired_forward_scores():
    from gold_observatory.minute_forecast import MinuteForecast, validate
    from gold_observatory.storage import Store
    rows = minutes(600); bundle = advanced_bundle(rows); validate(bundle)
    now = rows[241]['end_us']+5_000_000; store = Store(':memory:')
    engine = MinuteForecast(store, rows[240]['start_us']); engine.bundle = bundle; engine.incumbent = model_for(rows)
    engine.update(rows[:242], now, .01)
    run = copy.deepcopy(engine.current)
    assert run['model_version']=='minute-multiscale-v2:advanced-fixture'
    assert run['feature_count']==65 and run['context_minutes']==240
    assert run['incumbent_study_id']=='fixture' and run['targets']['next']['incumbent_probabilities']
    changed = copy.deepcopy(rows[:242]); changed[-1]['close'] += .01
    engine.latest_minute = None; engine.update(changed, now+1, .01)
    assert engine.current==run
    engine.update(rows[:252], rows[251]['end_us']+35_000_000, .01)
    import gzip, json
    outcomes = [json.loads(gzip.decompress(r[0])) for r in store.db.execute(
        'SELECT body FROM minute_forecast_outcomes WHERE run_id=?', (run['id'],))]
    assert len(outcomes)==2 and all('incumbent_brier' in r for r in outcomes)
    pairs = [r['paired_incumbent'] for r in engine.quality['items']]
    assert pairs and all(p['count']==1 for p in pairs)
    # A late receipt invalidates the entire required context, including old minutes.
    late = MinuteForecast(store, now); late.bundle = bundle
    changed = copy.deepcopy(rows[:242]); changed[60]['received_us'] = now+1
    late.update(changed, now, .01)
    assert late.current is None
    store.close()


def test_advanced_contract_rejects_cycles_bad_features_and_bad_ensembles():
    from gold_observatory.minute_forecast import validate
    bundle = advanced_bundle(minutes(600))
    model = {'kind': 'trees', 'classes': [0, 1, 2], 'baseline': [0., 0., 0.],
        'stages': [[[[0., 0, .5, 0, 0, False]]]*3]}
    bundle['heads']['forming']['model'] = model
    with pytest.raises(ValueError, match='tree path'): validate(bundle)
    model['stages'][0] = [[[0., 65, .5, 1, 1, False], [0., 0, 0., 0, 0, True]]]*3
    with pytest.raises(ValueError, match='tree feature'): validate(bundle)
    bundle['heads']['forming']['model'] = {'kind': 'ensemble', 'members': [{'kind': 'prior', 'probabilities': [.5, 0., .5]}], 'weights': [2.]}
    with pytest.raises(ValueError, match='ensemble'): validate(bundle)


def test_manifest_loads_advanced_and_frozen_incumbent_with_hash_checks(tmp_path):
    import gzip, hashlib, json
    from gold_observatory.minute_forecast import MinuteForecast
    from gold_observatory.storage import Store
    rows = minutes(600); root = tmp_path/'models'; root.mkdir()
    def save(bundle, directory):
        target = root/directory; target.mkdir()
        body = gzip.compress(json.dumps(bundle).encode()); (target/'model.json.gz').write_bytes(body)
        return {'schema': bundle['schema'], 'directory': directory, 'file': 'model.json.gz',
            'study_id': bundle['study_id'], 'sha256': hashlib.sha256(body).hexdigest(), 'execution_eligible': False}
    manifest = save(advanced_bundle(rows), 'advanced'); manifest['incumbent'] = save(model_for(rows), 'old')
    (root/'minute-current.json').write_text(json.dumps(manifest))
    store = Store(':memory:'); engine = MinuteForecast(store, 0, root); engine.refresh()
    assert engine.bundle and engine.incumbent and not engine.error
    (root/'old'/'model.json.gz').write_bytes(b'bad'); engine.stamp = None; engine.refresh()
    assert engine.bundle is None and engine.error
    store.close()


def test_probability_upgrade_is_not_a_directional_accuracy_claim():
    from scripts.publish_minute_research import decide
    rows = minutes(600); new = advanced_bundle(rows); old = model_for(rows)
    later = {'challenger': new['study_id'], 'incumbent': old['study_id'], 'heads': {}}
    for name in ('forming', 'next'):
        later['heads'][name] = {}
        for phase in ('1', '2', '3', '4'):
            new['heads'][name]['phases'][phase].update(brier=.4, baseline_brier=.5)
            later['heads'][name][phase] = {'origins': 1000, 'test_days': 11,
                'brier': .4, 'baseline_brier': .45, 'conditional_baseline_brier': .5, 'replacement_supported': False}
    result = decide(new, old, later)
    assert result['research_probability_upgrade'] and not result['directional_advantage_established']
    assert not result['classification_replacement_supported'] and not result['execution_eligible']
    later['heads']['next']['3']['brier'] = .6
    with pytest.raises(ValueError, match='every predeclared checkpoint'): decide(new, old, later)
