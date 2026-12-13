"""Freeze one published-flow research hypothesis before collecting its inputs.

This is a hypothesis/data protocol, not a fitted candidate, a prospective test
certificate, or a scheduled job. It never modifies either live model manifest.
"""
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.flow_telemetry import BIN_US, FEATURE_NAMES, VERSION


def main():
    source_names = ('flow_telemetry.py', 'providers.py', 'delta_depth.py', 'clock.py',
                    'advanced_minute_features.py', 'minute_features.py', 'research_features.py')
    sources = {name: hashlib.sha256((ROOT/'gold_observatory'/name).read_bytes()).hexdigest()
               for name in source_names}
    directory = ROOT/'data'/'forecast-research'
    manifest_hashes = {name: hashlib.sha256((directory/name).read_bytes()).hexdigest()
                       for name in ('minute-current.json', 'flow-current.json')}
    audit = ROOT/'artifacts'/'flow-capture-audit-20261021.json'
    plan = dict(schema='candlex-published-flow-hypothesis-v1', telemetry_schema=VERSION,
        hypothesis='Published top-of-book queue changes and received aggressor pressure add next-colour skill over identical price inputs.',
        status='input_collection_only_no_model_fitted', instrument='delta:PAXGUSD',
        target='Next unopened 5m close minus its own open; red below -0.01, green above 0.01, otherwise flat.',
        checkpoint_seconds_after_parent_open=240, data_lag_seconds=10, bin_us=BIN_US,
        receipt_time_bins=True, maximum_feature_event_time='strictly before checkpoint',
        persistence='Payload committed and availability stamped before checkpoint; unfinalized rows excluded.',
        price_features='Existing fixed 65 multiscale inputs at the same checkpoint in candidate and control.',
        added_features=FEATURE_NAMES, source_sha256=sources,
        audit_sha256=hashlib.sha256(audit.read_bytes()).hexdigest(),
        incumbent_manifest_sha256=manifest_hashes,
        quality=['All 23 completed receipt-time bins in the first 230 seconds must exist without overlap.',
            'One collector session and continuous checked-book/trade segments; no known interruptions.',
            'Verified public-book sequence and CRC; no attribution to individual order events.',
            'Reject unchecked clocks, future event stamps, >5s event delays, partial bins, ambiguous fingerprints and recorder failures.',
            'Trades remain unsequenced/unverified. Reconcile the first three full captured minutes to independently available venue totals before fitting; matching totals do not prove tape identity.'],
        candidate='One standardized regularized multinomial logistic model, C=0.1; no tree/deep-model search.',
        controls=['Identical estimator with price features only on identical origins/partitions.',
                  'Training class-frequency baseline.'],
        calibration='Earlier disjoint calibration partition only; fixed temperature choices 0.7,1,1.5,2,3.',
        selection='No selection of feature subsets or confidence thresholds on held-out labels.',
        confidence_threshold=.6,
        development='Training/calibration/confirmation dates and label purges must be frozen after a label-free availability audit and before any new candidate is fitted.',
        independent_test='Not registered yet. Register weights, hashes, decision rule and future outcome window before scoring; never count reconstructed issues as live evidence.',
        acceptance=dict(minimum_selected_calls=500, minimum_selected_dates=20,
            minimum_selected_coverage=.05, adjusted_selected_accuracy_lower_bound_above=.55,
            maximum_selected_ece=.08,
            paired_brier_improvement_required_against_all_controls=True,
            dependence='Seven-day block intervals plus an adjusted binomial lower bound; account for the accumulated research family.'),
        stop_rule='Stop this hypothesis if the predefined development comparison fails. Do not retune against its test or run variants until one passes.',
        operational_limits=dict(maximum_recorder_database_bytes=256*1024**2,
            maximum_queued_records=256, automatic_deletion=False,
            extra_public_subscriptions=0, runtime_training=False),
        missing_data='Sleep, shutdown, pauses and recorder caps stay missing; no candle-derived book/trade fabrication.',
        promotion_enabled=False, execution_enabled=False)
    raw = json.dumps(plan, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    identity = hashlib.sha256(raw).hexdigest()[:20]
    target = directory/('published-flow-'+identity)
    target.mkdir(parents=True, exist_ok=True)
    path = target/'hypothesis.json'
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError('Existing hypothesis cannot be overwritten')
    else:
        with path.open('xb') as output:
            output.write(raw)
        (target/'registration.json').write_text(json.dumps(dict(created_us=time.time_ns()//1000,
            hypothesis_sha256=hashlib.sha256(raw).hexdigest(), stage='input_collection_only'), indent=2), encoding='utf-8')
    print(json.dumps(dict(hypothesis_id=identity, path=str(path), stage=plan['status'],
                         active_models_changed=False, independent_test_registered=False)))


if __name__ == '__main__':
    main()
