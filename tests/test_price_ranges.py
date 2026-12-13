import numpy as np

from gold_observatory.price_range_study import dataset, partitions, correct, adjusted, loss, export
from gold_observatory.price_range_model import predict_numeric


def minute_rows(n=900):
    dtype = [(k, 'i8' if k.endswith('_us') else 'f8') for k in
             ('start_us', 'end_us', 'open', 'high', 'low', 'close', 'volume')]
    rows = np.zeros(n, dtype=dtype)
    rows['start_us'] = np.arange(n, dtype='int64')*60_000_000
    rows['end_us'] = rows['start_us']+60_000_000
    rows['open'] = 100+np.sin(np.arange(n)/10)
    rows['close'] = rows['open']+.1
    rows['low'] = rows['open']-.3
    rows['high'] = rows['close']+.3
    rows['volume'] = 100
    return rows


def test_price_features_never_see_unopened_target():
    rows = minute_rows(); before = dataset(rows)
    parent = before['origins'][0]
    after_rows = rows.copy()
    mask = (rows['start_us'] >= parent+300_000_000) & (rows['start_us'] < parent+600_000_000)
    for key in ('open', 'high', 'low', 'close'): after_rows[key][mask] += 10
    after = dataset(after_rows)
    ids = before['origins'] == parent
    assert np.array_equal(before['x'][ids], after['x'][ids])
    assert np.array_equal(before['mark'][ids], after['mark'][ids])
    assert np.array_equal(before['scale'][ids], after['scale'][ids])
    assert np.all(after['actual'][ids] == before['actual'][ids]+10)


def test_future_prefix_minute_cannot_change_earlier_checkpoint():
    rows = minute_rows(); before = dataset(rows); parent = before['origins'][0]
    ids = (before['origins'] == parent) & (before['phases'] == 1)
    modified = rows.copy(); mask = rows['start_us'] == parent+180_000_000
    for key in ('open', 'high', 'low', 'close'): modified[key][mask] += 1
    after = dataset(modified)
    assert np.array_equal(before['x'][ids], after['x'][ids])


def test_price_calibration_is_ordered_and_test_outcomes_do_not_choose_offsets():
    raw = np.tile([2., 0., -2.], (20, 1)); y = np.full(20, 3.)
    phases = np.tile([1, 2, 3, 4], 5)
    offsets = correct(raw, y, phases)
    q = adjusted(raw, phases, offsets)
    assert np.all(q[:, 0] <= q[:, 1]); assert np.all(q[:, 1] <= q[:, 2])
    assert np.all(q[:, 0] == -3); assert np.all(q[:, 2] == 3)
    assert loss(q, y)['coverage'].mean() == 1
    assert np.all(loss(q, y)['interval_score'] == 6)


def test_numeric_quantile_export_matches_sklearn():
    from sklearn.ensemble import HistGradientBoostingRegressor
    rng = np.random.default_rng(23); x = rng.normal(size=(100, 4)); y = x[:, 0]+rng.normal(size=100)
    model = HistGradientBoostingRegressor(loss='quantile', quantile=.1, max_iter=3,
        max_leaf_nodes=3, min_samples_leaf=10, early_stopping=False).fit(x, y)
    saved = export(model)
    assert np.allclose([predict_numeric(saved, row) for row in x], model.predict(x), atol=1e-10)


def test_chronological_partitions_purge_labels():
    from gold_observatory.historical_direction import iso_us
    starts = np.arange(iso_us('2026-08-30T00:00:00Z'), iso_us('2026-10-03T00:00:00Z'), 300_000_000)
    data = dict(origins=starts, label_ends=starts+600_000_000)
    parts = partitions(data)
    assert data['label_ends'][parts['fit']].max() < data['origins'][parts['calibration']].min()
    assert data['label_ends'][parts['calibration']].max() < data['origins'][parts['test']].min()


def runtime_fixture():
    from gold_observatory.advanced_minute_features import FEATURE_NAMES
    rows = [{k: (int(r[k]) if k.endswith('_us') else float(r[k])) for k in r.dtype.names}
            for r in minute_rows(260)]
    for row in rows: row.update(complete=True, received_us=row['end_us']+1)
    parent = rows[240]['start_us']
    evidence = dict(targets=1000, days=21, candidate=dict(coverage=.78),
                    gain_family_adjusted_interval=[.1, .3], price_range_gate_passed=True)
    bundle = dict(schema='candlex-price-range-v1', study_id='fixture', version='test',
        instrument='delta:PAXGUSD', timeframe='5m', tick_size=.01, feature_names=FEATURE_NAMES,
        experimental_price_range_supported=True, directional_accuracy_established=False, execution_eligible=False,
        models=[dict(baseline=v, stages=[[[0., 0, 0., 0, 0, True]]]) for v in (-2., 0., 2.)],
        offsets={str(p): .1 for p in (1, 2, 3, 4)},
        baseline={str(p): [-2.5, 0., 2.5] for p in (1, 2, 3, 4)},
        feature_low=[-1e6]*len(FEATURE_NAMES), feature_high=[1e6]*len(FEATURE_NAMES),
        evidence={str(p): evidence.copy() for p in (1, 2, 3, 4)},
        partitions=dict(trained_through_us=parent-3_000_000_000,
            calibrated_through_us=parent-2_000_000_000, test_end_us=parent-1_000_000_000))
    return rows, bundle, parent


def test_runtime_price_contract_rejects_cycles_and_unsupported_evidence():
    import copy
    import pytest
    from gold_observatory.conditional_price import validate
    _, bundle, _ = runtime_fixture(); validate(bundle)
    broken = copy.deepcopy(bundle); broken['models'][0]['stages'][0][0][-1] = False
    with pytest.raises(ValueError): validate(broken)
    broken = copy.deepcopy(bundle); broken['evidence']['3']['candidate']['coverage'] = .5
    with pytest.raises(ValueError): validate(broken)
    broken = copy.deepcopy(bundle); broken['directional_accuracy_established'] = True
    with pytest.raises(ValueError): validate(broken)


def test_price_issues_freeze_and_score_only_available_target_minutes():
    import copy
    import gzip
    import json
    from gold_observatory.conditional_price import PriceRanges
    from gold_observatory.storage import Store
    rows, bundle, parent = runtime_fixture(); now = rows[241]['end_us']+5_000_000
    store = Store(':memory:'); service = PriceRanges(store, parent); service.bundle = bundle
    service.update(rows, now, .01); issued = copy.deepcopy(service.current)
    assert issued['completed_minutes'] == 2
    assert issued['points'][0]['start_us'] == parent+300_000_000
    assert issued['points'][0]['end_us'] == parent+600_000_000
    assert 'candle_probabilities' not in issued['points'][0]
    revised = copy.deepcopy(rows); revised[241]['close'] += .01
    service.last_minute = None; service.update(revised, now+1, .01)
    assert service.current == issued
    assert service.snapshot('delta:BTCUSD', '5m', now)['status'] == 'unavailable'
    assert service.snapshot('delta:PAXGUSD', '15m', now)['status'] == 'unavailable'
    assert service.snapshot('delta:PAXGUSD', '5m', parent+300_000_000)['status'] == 'unavailable'
    service.update(rows, parent+650_000_000, .01)
    result = json.loads(gzip.decompress(store.db.execute('SELECT body FROM price_range_outcomes WHERE run_id=?', (issued['id'],)).fetchone()[0]))
    assert result['status'] == 'resolved' and result['observation_mode'] == 'forward'
    assert result['actual'] == rows[249]['close']
    assert result['absolute_error'] == abs(rows[249]['close']-issued['points'][0]['close'])
    store.close()


def test_price_gaps_future_receipts_and_restart_results_are_not_certificates():
    import copy
    import gzip
    import json
    from gold_observatory.conditional_price import PriceRanges, point_forecast
    from gold_observatory.storage import Store
    rows, bundle, parent = runtime_fixture(); now = rows[241]['end_us']+5_000_000
    late = copy.deepcopy(rows); late[241]['received_us'] = now+1
    assert point_forecast(bundle, late, now, .01) is None
    assert point_forecast(bundle, rows[1:], now, .02) is None
    assert point_forecast(bundle, rows[1:], now, .01) is None
    store = Store(':memory:'); service = PriceRanges(store, parent); service.bundle = bundle
    service.update(rows, now, .01); run = service.current
    service.started_us = now+100_000_000
    service.update(rows, parent+650_000_000, .01)
    out = json.loads(gzip.decompress(store.db.execute('SELECT body FROM price_range_outcomes WHERE run_id=?', (run['id'],)).fetchone()[0]))
    assert out['observation_mode'] == 'after_restart_reconstruction'
    store.close()


def test_hash_bound_price_loader_pauses_on_corruption(tmp_path):
    import gzip
    import hashlib
    import json
    from gold_observatory.conditional_price import PriceRanges
    from gold_observatory.models import canonical
    from gold_observatory.storage import Store
    rows, bundle, parent = runtime_fixture()
    directory = tmp_path/'model'; directory.mkdir()
    raw = gzip.compress(canonical(bundle).encode())
    artifact = directory/'candidate.json.gz'; artifact.write_bytes(raw)
    pointer = tmp_path/'price-range-current.json'
    manifest = dict(schema='candlex-price-range-v1', directory='model', file=artifact.name, study_id='fixture', execution_eligible=False,
                    sha256=hashlib.sha256(raw).hexdigest())
    pointer.write_text(json.dumps(manifest))
    store = Store(':memory:'); service = PriceRanges(store, parent, tmp_path)
    service.refresh(); assert service.bundle['study_id'] == 'fixture'
    artifact.write_bytes(raw+b'bad'); service.stamp = None; service.refresh()
    assert service.bundle is None and service.current is None and service.error
    store.close()
