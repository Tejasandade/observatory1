"""Replay every frozen 2026 challenge path and reconcile independent ledgers."""
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.challenge_funded_spot_2026 import DEST, register, datasets
from scripts.study_defensive_swing import checked, digest, write
from scripts.verify_funded_spot_swing import marked_ledger
from gold_observatory import funded_spot_swing as model
from gold_observatory.defensive_swing import score


def main():
    plan = register()
    report = checked(DEST / 'report.json')
    inputs = checked(DEST / 'inputs.json')
    if report['protocol_checksum'] != plan['checksum'] or inputs['protocol_checksum'] != plan['checksum']:
        raise ValueError('Challenge protocol binding differs')
    data = datasets()
    paths = orders = 0
    error = 0.
    for view, start in [('continuous', plan['continuous_start_us']), ('fresh_2026', plan['fresh_start_us'])]:
        for name, scenario in plan['scenarios'].items():
            control = model.simulate(data, plan['products'], 'vol_long_control', scenario, start, plan['end_us'])
            for policy in plan['policies']:
                item = report['results'][view][policy][name]
                replay = control if policy == 'vol_long_control' else model.simulate(
                    data, plan['products'], policy, scenario, start, plan['end_us'])
                with gzip.open(DEST / item['file'], 'rt') as f:
                    saved = json.load(f)
                if replay != saved or digest(replay) != item['path_checksum']:
                    raise ValueError('Frozen challenge replay differs')
                if score(replay, control if policy == 'defensive' else None) != item['score']:
                    raise ValueError('Challenge scores differ')
                # Product of all 2026 daily marks independently verifies the
                # incremental period boundary without selecting its best start.
                previous = 10000.
                logs = []
                for row in replay['history']:
                    if row['time_us'] > plan['fresh_start_us']:
                        logs.append(math.log(row['equity'] / previous))
                    previous = row['equity']
                if abs(math.expm1(sum(logs)) - item['incremental_2026_return']) > 1e-10:
                    raise ValueError('Incremental 2026 return boundary differs')
                for decision in replay['decisions']:
                    if decision['execute_us'] - decision['decision_us'] != scenario['delay_days'] * model.DAY:
                        raise ValueError('Declared decision delay differs')
                if abs(replay['reconciliation_error']) > 1e-6:
                    raise ValueError('Challenge lots do not reconcile')
                error = max(error, marked_ledger(replay, data))
                paths += 1
                orders += len(replay['orders'])
    result = {'verified_utc': datetime.now(timezone.utc).isoformat(),
              'protocol_checksum': plan['checksum'], 'report_checksum': report['checksum'],
              'input_manifest': inputs['checksum'], 'paths_reproduced': paths,
              'related_orders_reproduced': orders, 'maximum_independent_mark_error': error,
              'incremental_period_returns_verified': True,
              'challenge_passed': report['challenge_passed'],
              'failed_checks': [k for k, v in report['checks'].items() if not v],
              'network_used': False, 'live_db_used': False,
              'promotion_allowed': False, 'execution_enabled': False}
    result['checksum'] = digest(result)
    write(DEST / 'replay-proof.json', result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
