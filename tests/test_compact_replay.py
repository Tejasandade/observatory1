from collections import Counter
from copy import deepcopy

import pytest

from gold_observatory.replay import simulate_replay
from test_replay_workspace import bars, config
from test_autonomous import bar


@pytest.mark.parametrize('mode', ['followthrough', 'structure_close'])
@pytest.mark.parametrize('cost', [0, 100])
def test_compact_replay_preserves_full_trade_paths_and_rejections(mode, cost):
    rows = bars() + [bar(i, o=98, h=110, l=90, c=100).payload.model_dump() for i in range(23, 55)]
    frozen = deepcopy(rows)
    settings = config(costs=cost)
    full = simulate_replay(rows, settings, confirmation_mode=mode)
    compact = simulate_replay(rows, settings, confirmation_mode=mode, retain_details=False)
    for field in ('version', 'trades', 'skipped', 'summary', 'groups'):
        assert compact[field] == full[field]
    assert compact['diagnostics']['closed_state_counts'] == dict(Counter(r['stage'] for r in full['timeline']))
    assert compact['diagnostics']['skip_reasons'] == dict(Counter(r['reason'] for r in full['skipped']))
    assert compact['diagnostics']['bars'] == len(rows)
    assert compact['timeline'] == [] and compact['chart_patterns'] is None
    assert rows == frozen


def test_compact_admission_never_observes_future_extrema():
    seen = []
    def accept(trade):
        seen.append(deepcopy(trade))
        return {'allowed': True, 'policy': 'fixture', 'reason': 'fixture'}
    rows = bars()
    first = simulate_replay(rows, config(), admission_policy=accept, retain_details=False)
    attempts = deepcopy(seen)
    rows[-1].update(high=110, low=90, close=105)
    seen.clear()
    second = simulate_replay(rows, config(), admission_policy=accept, retain_details=False)
    assert seen == attempts and first['trades'][0]['entry'] == second['trades'][0]['entry']
    assert second['trades'][0]['outcome'] == 'ambiguous'
    assert second['trades'][0]['net_r'] is None
