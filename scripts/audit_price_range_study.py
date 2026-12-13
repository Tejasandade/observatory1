"""Read-only audit and matched comparison with the existing completed-bar range."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[name] = '1'
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from gold_observatory.price_range_study import dataset, PATHS, loss, adjusted, paired_interval
from gold_observatory.historical_direction import read_sources, iso_us
from gold_observatory.price_range_model import predict_numeric
from gold_observatory.conditional_price import validate
from gold_observatory.interval_screen import resample
from gold_observatory.research_features import features, portable_predict

root = Path('data/forecast-research'); directory = root/'price-range-0fb9d38b9877ed51dd8f'
plan = json.loads((directory/'plan.json').read_text()); report = json.loads((directory/'report.json').read_text())
checks = 0
def check(value, message):
    global checks
    if not value: raise AssertionError(message)
    checks += 1
for name, value in plan['fingerprints'].items():
    check(hashlib.sha256((Path('gold_observatory')/name).read_bytes()).hexdigest() == value, 'Source changed: '+name)
for name, value in plan['protected_manifests'].items():
    check(hashlib.sha256((root/name).read_bytes()).hexdigest() == value, 'Manifest changed: '+name)
raw = (directory/'candidate.json.gz').read_bytes()
check(hashlib.sha256(raw).hexdigest() == report['candidate_sha256'], 'Candidate hash')
check(hashlib.sha256((directory/'predictions.npz').read_bytes()).hexdigest() == report['predictions_sha256'], 'Prediction hash')
bundle = validate(json.loads(gzip.decompress(raw)))
source, audits = read_sources(PATHS)
check(audits == plan['sources'], 'Historical source revisions changed')
source = source[source['end_us'] <= iso_us(plan['config']['test_end'])]
data = dataset(source); ids = data['parts']['test']
saved = np.load(directory/'predictions.npz')
for key in ('origins', 'phases', 'actual'):
    check(np.array_equal(saved[key], data[key][ids]), 'Reconstructed '+key)
parts = data['parts']
check(data['label_ends'][parts['fit']].max() < data['origins'][parts['calibration']].min(), 'Fit purge')
check(data['label_ends'][parts['calibration']].max() < data['origins'][ids].min(), 'Calibration purge')
for index in range(0, len(ids), max(1, len(ids)//40)):
    pos = ids[index]
    q = np.array([[predict_numeric(m, data['x'][pos]) for m in bundle['models']]])
    q = adjusted(q, data['phases'][pos:pos+1], bundle['offsets'])
    q = data['mark'][pos]+data['scale'][pos]*q
    check(np.allclose(q[0], saved['predictions'][index], atol=1e-9), 'Portable range reconstruction')
for phase in (1, 2, 3, 4):
    mask = saved['phases'] == phase
    for label, key in [('candidate', 'predictions'), ('mark_baseline', 'baseline_predictions')]:
        scores = loss(saved[key][mask], saved['actual'][mask])
        for name, value in scores.items():
            check(np.isclose(value.mean(), report['phases'][str(phase)][label][name]), 'Saved score '+name)

# The incumbent's own 5m feature/price head uses only bars completed before the parent.
manifest = json.loads((root/'current.json').read_text()); entry = manifest['files']['5m']
artifact = root/manifest['directory']/entry['file']
check(hashlib.sha256(artifact.read_bytes()).hexdigest() == entry['sha256'], 'Incumbent hash')
old = json.loads(gzip.decompress(artifact.read_bytes())); head = old['price_heads']['2']
bars = resample(source, '5m'); parents = np.unique(saved['origins']); predictions = {}
for parent in parents:
    end = np.searchsorted(bars['end_us'], parent, side='right')
    window = [{k: (int(r[k]) if k.endswith('_us') else float(r[k])) for k in bars.dtype.names} for r in bars[max(0, end-60):end]]
    f = features(window, .01)
    if not f or not window or window[-1]['end_us'] != parent: continue
    mid = f['reference']+portable_predict(head['model'], f['values'])*f['scale']
    radius = head['radius80']*f['scale']; predictions[int(parent)] = [max(.01, mid-radius), max(.01, mid), mid+radius]
matched = np.array([int(s) in predictions for s in saved['origins']])
old_q = np.array([predictions.get(int(s), [np.nan]*3) for s in saved['origins']])
comparison = {}
for phase in (1, 2, 3, 4):
    mask = matched & (saved['phases'] == phase)
    current = loss(old_q[mask], saved['actual'][mask]); candidate = loss(saved['predictions'][mask], saved['actual'][mask])
    gain = current['interval_score']-candidate['interval_score']
    comparison[str(phase)] = dict(targets=int(mask.sum()),
        incumbent={k: float(v.mean()) for k, v in current.items()},
        candidate={k: float(v.mean()) for k, v in candidate.items()},
        interval_score_gain=float(gain.mean()), gain_family_adjusted_interval=paired_interval(gain, saved['origins'][mask]))
    check(mask.sum() >= 500, 'Matched incumbent sample size')
output = dict(checks_passed=checks, study_id=report['study_id'],
    comparison_basis='Different information cutoffs disclosed: existing completed-5m issue versus later completed-minute prefixes. Same target and rows.',
    incumbent_comparison=comparison, directional_accuracy_established=False, execution_eligible=False)
Path('artifacts/price-range-0fb9d38b9877ed51dd8f-audit.json').write_text(json.dumps(output, indent=2), encoding='utf-8')
print(json.dumps(output, indent=2))
