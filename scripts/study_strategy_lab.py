"""Run bounded, sequential multi-expert research from verified frozen inputs."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import canonical, digest, now_us
from gold_observatory.strategy_lab import (EXPERTS, SCENARIOS, review,
                                          specification, study_cohort)
from scripts.study_extended_entries import read_frozen, atomic

SOURCE = ROOT / 'artifacts/extended-entries-20261102'


def run(destination):
    out = (ROOT / destination).resolve()
    if not out.is_relative_to(ROOT / 'artifacts') or out.exists():
        raise ValueError('Use a new artifacts directory; never overwrite research evidence')
    inventory_doc = json.loads((SOURCE / 'inputs.json').read_text())
    if digest(inventory_doc['inventory']) != inventory_doc['checksum']:
        raise ValueError('Frozen input inventory changed')
    cost_doc = json.loads((SOURCE / 'specification.json').read_text())
    if digest({k: v for k, v in cost_doc.items() if k != 'checksum'}) != cost_doc['checksum']:
        raise ValueError('Cost source changed')
    out.mkdir(parents=True)
    costs = {k: {**v, 'fee_per_side': (.0001 if k == 'delta:PAXGUSD' else .0005) * 1.18}
             for k, v in cost_doc['scenarios'].items()}
    spec = specification() | {'registered_us': now_us(), 'input_manifest': str(SOURCE / 'inputs.json'),
        'input_checksum': inventory_doc['checksum'], 'costs': costs,
        'code_sha256': hashlib.sha256((ROOT / 'gold_observatory/strategy_lab.py').read_bytes()).hexdigest(),
        'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'fee_sources': ['https://www.delta.exchange/fees?tab=trading-fees',
                       'https://prod-landing-page.delta.exchange/futures-guide-pax-gold-token'],
        'cost_basis': 'Current fee/GST scenario on both notional legs, floored by existing declared round-trip allowance; separate modeled spread/slippage. Historical fee/funding/queue fills not verified.',
        'multiplicity_trials': (len(EXPERTS) + 3) * sum(len(v) for v in inventory_doc['inventory'].values()),
        'historical_news_and_order_flow': 'Excluded: as-of actual/consensus and complete historical aggressor/depth inputs not available in these files'}
    spec['checksum'] = digest(spec)
    atomic(out / 'specification.json', spec)
    report = {'specification_checksum': spec['checksum'], 'cohorts': [], 'execution_enabled': False,
              'promotion_allowed': False, 'reliability_established': False, 'started_us': now_us()}
    began = time.monotonic()
    for market, frames in inventory_doc['inventory'].items():
        for frame, source in frames.items():
            bars = read_frozen(SOURCE, source)
            cohort = {'instrument': market, 'timeframe': frame, 'input': source,
                      'cost': costs[market], 'scenarios': {}}
            if len(bars) < 200:
                raise ValueError('Insufficient cohort for declared eight-fold schedule')
            for name, scenario in SCENARIOS.items():
                result, trades = study_cohort(bars, costs[market], scenario, spec['multiplicity_trials'])
                for model, paths in trades.items():
                    result['models'][model]['path_checksum'] = digest(paths)
                path = out / f"{market.split(':')[1]}-{frame}-{name}-paths.jsonl.gz"
                with gzip.open(path, 'xb') as stream:
                    for model, paths in trades.items():
                        for trade in paths:
                            stream.write((canonical({'model': model, **trade}) + '\n').encode())
                result['paths_file'] = path.name
                cohort['scenarios'][name] = result
                print(json.dumps({'market': market, 'frame': frame, 'scenario': name,
                                  'bars': len(bars), 'completed_cohorts': len(report['cohorts']),
                                  'elapsed_s': round(time.monotonic() - began, 1)}), flush=True)
                atomic(out / 'progress.json', {**report, 'current': {'market': market, 'frame': frame, 'scenario': name}})
                del trades
            for model, result in cohort['scenarios']['base']['models'].items():
                result['review'] = review(result, cohort['scenarios']['double_cost']['models'][model],
                                          cohort['scenarios']['delay_funding']['models'][model])
            report['cohorts'].append(cohort)
            atomic(out / 'progress.json', report)
            del bars
    report['completed_us'] = now_us(); report['elapsed_s'] = time.monotonic() - began
    report['checksum'] = digest(report)
    atomic(out / 'study.json', report)
    print(json.dumps({'completed': len(report['cohorts']), 'elapsed_s': report['elapsed_s'],
                      'checksum': report['checksum']}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', default='artifacts/strategy-lab-20261102')
    run(parser.parse_args().destination)
