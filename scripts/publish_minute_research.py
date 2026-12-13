"""Publish a verified probability-model upgrade to research only, with rollback.

A lower proper scoring loss is sufficient to test a probability model online.
It is not evidence of directional accuracy, a profitable strategy, or a path.
"""
import argparse
import gzip
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gold_observatory.minute_forecast import validate
from gold_observatory.models import canonical, now_us


def decide(candidate, incumbent, comparison):
    if (candidate['schema']!='candlex-minute-v2' or incumbent['schema']!='candlex-minute-v1'
            or comparison['challenger']!=candidate['study_id'] or comparison['incumbent']!=incumbent['study_id']):
        raise ValueError('Comparison does not match the frozen candidate and incumbent')
    for name in ('forming', 'next'):
        for phase in ('1', '2', '3', '4'):
            later = comparison['heads'][name][phase]; old = candidate['heads'][name]['phases'][phase]
            if (later['origins']<500 or later['test_days']<7 or later['brier']>=later['baseline_brier']
                    or later['brier']>=later['conditional_baseline_brier'] or old['brier']>=old['baseline_brier']):
                raise ValueError('The richer probability model did not improve every predeclared checkpoint')
    return {'research_probability_upgrade': True, 'directional_advantage_established': False,
        'classification_replacement_supported': all(r['replacement_supported']
            for head in comparison['heads'].values() for r in head.values()),
        'reason': 'Lower Brier loss at all four phases for both separate targets in the older test and later comparison. '
            'Later classification differences remain uncertain; directional gates remain unchanged.',
        'scope': 'PAXGUSD 5m candle-colour probabilities only', 'execution_eligible': False,
        'price_path_improved': False, 'prospective_check': 'Frozen incumbent predictions are recorded from the same issue-time inputs; restart reconstructions stay excluded.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory', required=True); p.add_argument('--comparison', required=True)
    p.add_argument('--root', default='data/forecast-research'); p.add_argument('--decision', required=True)
    p.add_argument('--publish', action='store_true'); args = p.parse_args()
    root = Path(args.root).resolve(); directory = (root/args.directory).resolve()
    if directory.parent!=root: raise ValueError('Candidate must be inside the research root')
    previous_path = root/'minute-current.json'; previous = previous_path.read_bytes(); manifest = json.loads(previous)
    old_directory = (root/manifest['directory']).resolve(); old_path = (old_directory/manifest['file']).resolve()
    if old_directory.parent!=root or old_path.parent!=old_directory: raise ValueError('Invalid incumbent path')
    candidate_raw = (directory/'model.json.gz').read_bytes(); old_raw = old_path.read_bytes()
    if hashlib.sha256(old_raw).hexdigest()!=manifest['sha256']: raise ValueError('Incumbent integrity check failed')
    if len(candidate_raw)>256*1024: raise ValueError('Numeric model budget exceeded')
    candidate = validate(json.loads(gzip.decompress(candidate_raw))); incumbent = validate(json.loads(gzip.decompress(old_raw)))
    comparison_raw = Path(args.comparison).read_bytes(); comparison = json.loads(comparison_raw)
    hashes = {'challenger': hashlib.sha256(candidate_raw).hexdigest(), 'incumbent': hashlib.sha256(old_raw).hexdigest()}
    if hashes!=comparison['model_hashes']: raise ValueError('Model hashes differ from the evaluated artifacts')
    decision = {**decide(candidate, incumbent, comparison), 'created_us': now_us(), 'published': args.publish,
        'study_id': candidate['study_id'], 'incumbent_study_id': incumbent['study_id'], 'model_hashes': hashes,
        'comparison_sha256': hashlib.sha256(comparison_raw).hexdigest(), 'comparison': args.comparison}
    if args.publish:
        output = Path(args.decision)
        if output.exists(): raise ValueError('Publication decision already exists')
        output.parent.mkdir(parents=True, exist_ok=True)
        rollback = output.with_suffix('.previous-manifest.json'); rollback.write_bytes(previous)
        output.write_text(canonical(decision), encoding='utf-8')
        new = {'schema': candidate['schema'], 'study_id': candidate['study_id'], 'directory': directory.name,
            'file': 'model.json.gz', 'sha256': hashes['challenger'], 'execution_eligible': False,
            'incumbent': {k: manifest[k] for k in ('directory', 'file', 'study_id', 'sha256')}}
        temporary = root/'minute-current.tmp'; temporary.write_text(canonical(new), encoding='utf-8'); temporary.replace(previous_path)
    print(canonical(decision))


if __name__=='__main__': main()
