import copy
import math

import pytest

from gold_observatory.forecast import states, scores, clean_bars
from gold_observatory.multiscale_forecast import contexts, pools, mixture, project
from gold_observatory.forecast_intervals import forecast_interval
from gold_observatory.live_forecast import prepare
from test_forecast_intervals import rows


def test_context_uses_only_completed_contiguous_scales_and_preserves_missing_volume():
    data = rows(n=430)
    data[-1]['volume'] = None
    result = contexts(data, states(data))[429][1]
    assert [r['bars'] for r in result] == [4, 16, 64]
    assert all(r['relative_volume'] is None for r in result)
    data[-8]['start_us'] += 1
    assert 429 not in contexts(data, states(data))


def test_selection_has_no_future_outcomes_and_requires_all_three_improvements():
    data = rows(n=600); base = states(data)
    result = project(data, base, 599, .1)
    check = result['context_selection']
    assert check['last_outcome_us'] < data[-6]['end_us']
    assert check['reliable'] is False
    expected = (check['checks'] >= 12 and check['candidate']['colour_brier'] < check['baseline']['colour_brier']-.002
        and check['candidate']['direction_brier'] < check['baseline']['direction_brier']-.002
        and check['candidate']['scaled_close_mae'] <= check['baseline']['scaled_close_mae'])
    assert (check['weight'] == .5) == expected
    modified = copy.deepcopy(data)
    for r in modified[430:]:
        for k in ('open','high','low','close'): r[k] *= 10
    assert project(data, base, 429, .1) == project(modified, states(modified), 429, .1)


@pytest.mark.parametrize('market', ['delta:BTCUSD', 'delta:PAXGUSD'])
@pytest.mark.parametrize('frame', ['1m', '5m', '30m', '4h', '1d', '1w', '1M', '12M'])
def test_each_market_and_interval_has_its_own_coherent_literal_targets(market, frame):
    data = rows(frame, n=430); now = data[-1]['end_us']+1_000_000
    result = forecast_interval(data, market, frame, now, .01)
    assert result['instrument'] == market and result['timeframe'] == frame
    assert result['status'] == 'experimental'
    assert result['candle_deadband'] == 0.
    assert result['market_context']['as_of_us'] == data[-1]['end_us']
    assert sum(result['scenario_weights']) == pytest.approx(1.)
    assert all(t < result['origin_end_us'] for t in result['selected_origins_us'])
    for p in result['points']:
        assert p['low'] <= min(p['open'], p['close']) <= max(p['open'], p['close']) <= p['high']
        assert p['lower'] <= p['inner_lower'] <= p['inner_upper'] <= p['upper']
        assert sum(p['candle_probabilities'].values()) == pytest.approx(1.)
    # Outcome scoring keeps literal green/red separate from the movement band.
    future = rows(frame, n=436)[430:]
    assert scores(result, future)['status'] == 'resolved'


def test_actual_path_weights_and_scaling_survive_advanced_live_preparation():
    data = rows('5m', n=600); now = data[-1]['end_us']+1_000_000
    result = forecast_interval(data, 'delta:PAXGUSD', '5m', now, .01)
    context = prepare(data, result, now)
    assert context['priors'] == result['scenario_weights']
    assert len(context['samples']) == len(result['selected_origins_us'])
    assert all(math.isfinite(x) for p in context['samples'] for r in p for x in r.values())


def test_short_history_keeps_base_without_faking_multiscale_support():
    data = rows(n=250)
    result = project(data, states(data), 249, .1)
    assert result['context_selection']['weight'] == 0.
    assert result['context_selection']['checks'] < 12


def test_future_append_cannot_evict_inputs_from_bounded_history():
    data=rows(n=600); now=data[-1]['end_us']+1000
    future=rows(n=800)[600:]
    revision={**data[-20],'received_us':now+1,'close':data[-20]['high']}
    assert clean_bars(data+future+[revision],now)==clean_bars(data,now)
