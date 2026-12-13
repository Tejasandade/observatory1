"""Read-only reproduction of fixed joint-model outcomes and provenance."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from gold_observatory.joint_path_study import dataset, expand, CONFIG, path_scores, colour
from gold_observatory.historical_direction import read_sources, iso_us
from gold_observatory.price_range_study import PATHS
from gold_observatory.price_range_model import predict_numeric
from gold_observatory.forecast_study import brier, temperature

root = Path('data/forecast-research'); directory = root/'joint-path-e6419ea8f7adf8cea14d'
plan = json.loads((directory/'plan.json').read_text()); report = json.loads((directory/'report.json').read_text())
checks = 0
def check(value, message):
    global checks
    if not value: raise AssertionError(message)
    checks += 1
for name, expected in plan['fingerprints'].items():
    check(hashlib.sha256((Path('gold_observatory')/name).read_bytes()).hexdigest() == expected, 'Source fingerprint '+name)
for name, expected in plan['protected_manifests'].items():
    check(hashlib.sha256((root/name).read_bytes()).hexdigest() == expected, 'Active manifest '+name)
for name, expected in report['artifact_hashes'].items():
    check(hashlib.sha256((directory/name).read_bytes()).hexdigest() == expected, 'Artifact '+name)
source, audits = read_sources(PATHS); check(audits == plan['sources'], 'Original candle revisions')
source = source[source['end_us'] <= iso_us(CONFIG['test_end'])]
data = dataset(source); ids = data['parts']['test']; lib = data['parts']['library']
saved = np.load(directory/'predictions.npz'); donors = np.load(directory/'donors.npz')
numeric = json.loads(gzip.decompress((directory/'numeric-model.json.gz').read_bytes()))
check(np.array_equal(saved['origins'], data['origins'][ids]), 'Test origins')
check(np.array_equal(saved['targets'], data['targets'][ids]), 'Own-open labels')
check(np.array_equal(saved['actual_path'], data['actual_path'][ids]), 'Entire true minute grid')
check(np.isfinite(saved['samples']).all() and (saved['samples'] > 0).all(), 'Coherent positive price samples')
check(np.array_equal(donors['features'], data['x'][lib]), 'Earlier donor inputs')
check(np.array_equal(donors['residuals'], data['path'][lib]), 'Donor payload is the normalized source path')
# The frozen writer names this field "residuals" but stores source paths.
# Reconstruct the fitted residual explicitly; do not change the saved study.
donor_centres = np.array([predict_numeric(numeric['model'], x)
    for x in expand(donors['features'])]).reshape(-1, 7)
residuals = donors['residuals']-donor_centres
parts = data['parts']
for left, right in [('fit', 'library'), ('library', 'calibration'), ('calibration', 'test')]:
    check(data['label_ends'][parts[left]].max() < data['origins'][parts[right]].min(), 'Purged '+left+'/'+right)
metric = [numeric['feature_names'].index(n) for n in CONFIG['metric_features']]
sigma = np.maximum(.05, data['x'][parts['fit']][:, metric].std(axis=0))
for index in range(0, len(ids), max(1, len(ids)//40)):
    pos = ids[index]
    centre = np.array([predict_numeric(numeric['model'], x) for x in expand(data['x'][pos:pos+1])])
    distance = ((donors['features'][:, metric]/sigma-data['x'][pos, metric]/sigma)**2).sum(axis=1)
    nearest = np.argsort(distance, kind='stable')[:CONFIG['donors']]
    normalized = centre+residuals[nearest]
    replay = data['mark'][pos]+data['scale'][pos]*normalized
    baseline = data['mark'][pos]+data['scale'][pos]*data['path'][lib][nearest]
    check(np.allclose(replay, saved['samples'][index], atol=1e-9), 'Intact candidate path reproduction')
    check(np.allclose(baseline, saved['baseline_samples'][index], atol=1e-9), 'Matched baseline reproduction')
    check(np.allclose(temperature(colour(normalized[None], data['scale'][pos:pos+1]), report['temperature'])[0],
        saved['probabilities'][index], atol=1e-9), 'Joint own-open colour reconstruction')
for label, samples, bounds in [('candidate', 'samples', 'tube'), ('baseline', 'baseline_samples', 'baseline_tube')]:
    scores = path_scores(saved[samples], saved[bounds], saved['actual_path'])
    for name, values in scores.items(): check(np.isclose(values.mean(), report['path'][label][name]), 'Path '+name)
    check((saved[bounds][:, 0] <= saved[bounds][:, 1]).all() and
          (saved[bounds][:, 1] <= saved[bounds][:, 2]).all(), 'Ordered bands')
check(np.isclose((saved['probabilities'].argmax(axis=1) == saved['targets']).mean(), report['direction']['accuracy']), 'Direction hit rate')
check(np.isclose(brier(saved['probabilities'], saved['targets']).mean(), report['direction']['brier']), 'Direction probability score')
check(np.allclose(saved['probabilities'].sum(axis=1), 1), 'Probability simplex')
check((saved['probabilities'] >= 0).all() and (saved['probabilities'] <= 1).all(), 'Probability domain')
check(report['published'] is False and report['execution_eligible'] is False, 'No model promotion/orders')
check(report['reliable_direction_established'] is False and report['reliable_path_established'] is False, 'No false reliability')
output = dict(checks_passed=checks, study_id=report['study_id'],
    matched_accuracy={name: float((saved[key].argmax(axis=1) == saved['targets']).mean())
        for name, key in [('joint_candidate', 'probabilities'), ('frozen_minute_model', 'frozen_probabilities'), ('training_frequency', 'frequency')]},
    target_count=len(ids), dates=report['path']['dates'],
    artifact_bytes=sum(p.stat().st_size for p in directory.iterdir() if p.is_file()),
    donor_layout_note='Frozen donors.npz residuals field contains normalized source paths. Subtract the exported model donor predictions to reconstruct residuals. No artifacts or predictions were rewritten.',
    reliable_direction_established=False, reliable_path_established=False, execution_eligible=False)
Path('artifacts/joint-path-e6419ea8f7adf8cea14d-audit.json').write_text(json.dumps(output, indent=2), encoding='utf-8')
print(json.dumps(output, indent=2))
