"""Cost-aware 24-hour native-contract research engine; no live orders.

Learns the net payoff of explicit long/short actions, not candle colour.
Features precede the decision, entry waits an extra hour, outcomes are purged
at fit boundaries, and selected actions are scored only after costs.
"""
from collections import Counter
import math

from . import trade_quality as tq
from .strategy_lab import contexts, adverse_grid

VERSION = 'session-net-engine-v1'
HOUR = 3_600_000_000
SETTINGS = {'holding_hours': 24, 'stop_atr': 3., 'decision_stride_hours': 6,
            'maximum_cost_to_risk': .25, 'minimum_expected_net_r': .15,
            'minimum_probability_positive_net': .55,
            'adverse_annual_carry': .1095, 'reference_lag_seconds': 60,
            'regressor': {'max_iter': 120, 'max_leaf_nodes': 7, 'max_depth': 3,
                          'min_samples_leaf': 60, 'l2_regularization': 10.,
                          'learning_rate': .05, 'random_state': 20261103,
                          'early_stopping': False},
            'classifier': {'C': .1, 'max_iter': 600, 'random_state': 20261103}}
SCENARIOS = {'base': {'lag_hours': 1, 'cost_multiplier': 1., 'annual_carry': .1095,
                       'worst_bar_stop': False},
             'stress': {'lag_hours': 2, 'cost_multiplier': 2., 'annual_carry': .219,
                        'worst_bar_stop': True}}


def simulate_action(bars, context, i, side, cost, scenario):
    """Frozen decision-risk units; worse stop gaps, no target-order ambiguity."""
    j = i + 1 + scenario['lag_hours']; last = j + SETTINGS['holding_hours'] - 1
    if j >= len(bars): return None, 'entry_boundary'
    if any(bars[k]['end_us'] != bars[k+1]['start_us'] for k in range(i, j)):
        return None, 'entry_gap'
    tick = cost['tick']; mul = scenario['cost_multiplier']
    risk = math.ceil(SETTINGS['stop_atr'] * context[i]['atr'] / tick) * tick
    friction = (cost['spread']/2 + cost['slippage']) * mul
    raw = bars[j]['open']; entry = adverse_grid(raw + side*friction, tick, side)
    # Risk is known at the decision, while fee/admission feasibility is checked
    # again at the modeled fill. No price-level limit fill is fabricated.
    fees = max(cost['costs'], 2*entry*cost['fee_per_side']) * mul
    reserve = entry*scenario['annual_carry']*24/8760
    if risk < 3*tick or (fees+reserve+2*friction)/risk > SETTINGS['maximum_cost_to_risk']:
        return None, 'cost_to_risk'
    stop = entry-side*risk
    denominator = risk+fees+reserve+2*friction
    common = {'market': cost['market'], 'frame': '1h', 'side': side,
              'signal_us': bars[i]['end_us'], 'entry_us': bars[j]['start_us'],
              'entry_index': j, 'entry': entry, 'stop': stop, 'risk': risk,
              'denominator': denominator, 'decision_atr': context[i]['atr']}
    high_notional_hours = 0.
    for k in range(j, min(last+1, len(bars))):
        b = bars[k]
        if k > j and bars[k-1]['end_us'] != b['start_us']:
            return {**common, 'exit_us': b['end_us'], 'status': 'unknown_path',
                    'net_r': None, 'reason': 'Missing held hour'}, None
        high_notional_hours += b['high']
        hit = b['low'] <= stop if side > 0 else b['high'] >= stop
        gap = b['open'] <= stop if side > 0 else b['open'] >= stop
        if hit or k == last:
            price = b['open'] if gap else stop if hit else b['close']
            if hit and scenario['worst_bar_stop']:
                price = min(price,b['low']) if side > 0 else max(price,b['high'])
            exit_ = adverse_grid(price-side*friction, tick, -side)
            commission = max(cost['costs'], (entry+exit_)*cost['fee_per_side']) * mul
            carry = high_notional_hours*scenario['annual_carry']/8760
            gross = side*(exit_-entry); net = gross-commission-carry
            return {**common, 'exit_us': b['end_us'], 'exit_index': k,
                    'exit': exit_, 'status': 'stop_gap' if gap else 'stopped' if hit else 'time_exit',
                    'gross_price_pnl': gross, 'fees': commission, 'carry': carry,
                    'net_price_pnl': net, 'net_r': net/denominator}, None
    return {**common, 'exit_us': bars[-1]['end_us'], 'status': 'unknown_path',
            'net_r': None, 'reason': 'Incomplete holding horizon'}, None


def build(bars, market, references, cost, scenario):
    context = contexts(bars); rows = []; excluded = Counter()
    for i in range(60,len(bars)):
        if bars[i]['end_us'] % (6*HOUR): continue
        if context[i] is None: excluded['warmup_or_gap'] += 1; continue
        economic = references.vector(market,bars[i]['end_us'])
        if economic is None: excluded['missing_lagged_reference'] += 1; continue
        for side in (1,-1):
            price = tq.price_vector(bars,context,i,market,'1h',side,cost)
            if price is None: excluded['missing_price_context'] += 1; continue
            trade,reason = simulate_action(bars,context,i,side,cost,scenario)
            if reason: excluded[reason] += 1
            rows.append({'market': market, 'side': side, 'event_us': bars[i]['end_us'],
                         'features': price+economic, 'trade': trade})
    return rows,dict(excluded)


def fit_rows(rows,lower,upper):
    return [r for r in rows if lower <= r['event_us'] < upper and r['trade']
            and r['trade']['exit_us'] < upper and r['trade']['net_r'] is not None]


def select(rows,expected,probabilities,lower,upper,scenario):
    if not len(rows)==len(expected)==len(probabilities): raise ValueError('Prediction alignment differs')
    choices={};last_decision=upper-(SETTINGS['holding_hours']+scenario['lag_hours'])*HOUR
    for r,p,q in zip(rows,expected,probabilities):
        if not lower<=r['event_us']<last_decision:continue
        if not math.isfinite(float(p)) or not math.isfinite(float(q)) or not 0<=q<=1:raise ValueError('Invalid prediction')
        if p<.15 or q<.55:continue
        key=(r['market'],r['event_us']);old=choices.get(key)
        if old is None or (p,q,r['side'])>(old[1],old[2],old[0]['side']):choices[key]=(r,float(p),float(q))
    busy={};result=[];rejected=overlap=0
    for r,p,q in sorted(choices.values(),key=lambda x:(x[0]['event_us'],x[0]['market'])):
        # Side selection is made before checking the future modeled fill. A
        # rejected selected side cannot be swapped for its profitable opposite.
        if r['event_us']<busy.get(r['market'],0):overlap+=1;continue
        trade=r['trade']
        if not trade:rejected+=1;continue
        busy[r['market']]=trade['exit_us']
        result.append({**trade,'predicted_net_r':p,'probability_positive_net':q})
    return result,{'selected_fill_rejected':rejected,'overlap_skipped':overlap}
