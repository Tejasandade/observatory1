"""Offline causal regime inputs, separate target labels and bracket scenarios."""
import math

from .advanced_minute_features import CONTEXT, FEATURE_NAMES as PRICE_NAMES, advanced_features
from .minute_features import MINUTE, PARENT

FEATURE_NAMES = PRICE_NAMES+['efficiency_60', 'sigma_60_bps']
HEADS = {'next_colour': {'horizon': 5, 'end_minutes': 10, 'neutral_sigma': 0., 'span_minutes': 5},
    'move_15m': {'horizon': 15, 'end_minutes': 19, 'neutral_sigma': .25, 'span_minutes': 15},
    'move_30m': {'horizon': 30, 'end_minutes': 34, 'neutral_sigma': .25, 'span_minutes': 30}}


def bracket_returns(opening, high, low, close, risk, reward=1.5):
    """One-minute delayed hypothetical entries; stop gaps use worse open prices.

    Both barriers inside a minute remain an interval, never an invented order.
    Output is price return in bps, not account return or verified exchange fills.
    """
    import numpy as np
    entry = opening[:, 0]; results = []
    for side in (1, -1):
        stop = entry-side*risk; target = entry+side*reward*risk
        remaining = np.ones(len(entry), dtype=bool)
        lower = side*(close[:, -1]-entry); upper = lower.copy()
        for k in range(opening.shape[1]):
            op = opening[:, k]
            gap_stop = remaining & (side*(op-stop)<=0)
            lower[gap_stop] = upper[gap_stop] = side*(op[gap_stop]-entry[gap_stop]); remaining[gap_stop] = False
            gap_target = remaining & (side*(op-target)>=0)
            lower[gap_target] = upper[gap_target] = reward*risk[gap_target]; remaining[gap_target] = False
            hit_stop = (low[:, k]<=stop) if side==1 else (high[:, k]>=stop)
            hit_target = (high[:, k]>=target) if side==1 else (low[:, k]<=target)
            both = remaining & hit_stop & hit_target
            lower[both] = -risk[both]; upper[both] = reward*risk[both]; remaining[both] = False
            stopped = remaining & hit_stop
            lower[stopped] = upper[stopped] = -risk[stopped]; remaining[stopped] = False
            taken = remaining & hit_target
            lower[taken] = upper[taken] = reward*risk[taken]; remaining[taken] = False
        results.extend([lower/entry*1e4, upper/entry*1e4])
    return np.column_stack(results)


def dataset(rows, tick):
    import numpy as np
    from .advanced_minute_study import vectors
    ids = np.arange(CONTEXT, len(rows)-33)
    ids = ids[rows['start_us'][ids] % PARENT==0]
    capacity = len(ids); x = np.empty((capacity, len(FEATURE_NAMES)))
    origins = np.empty(capacity, dtype='int64'); count = rejected = 0
    targets = {name: np.empty(capacity, dtype='int8') for name in HEADS}
    scenarios = {name: np.empty((capacity, 4)) for name in HEADS}
    risks = {name: np.empty(capacity) for name in HEADS}
    for offset in range(0, capacity, 256):
        positions = ids[offset:offset+256]
        block = rows[positions[:, None]+np.arange(-CONTEXT, 34)]
        valid = (np.diff(block['start_us'], axis=1)==MINUTE).all(axis=1)
        valid &= ((block['end_us']-block['start_us'])==MINUTE).all(axis=1)
        for k in ('open', 'high', 'low', 'close'):
            valid &= (np.isfinite(block[k]) & (block[k]>0)).all(axis=1)
        valid &= ((block['low']<=np.minimum(block['open'], block['close']))
            & (np.maximum(block['open'], block['close'])<=block['high'])).all(axis=1)
        rejected += int((~valid).sum()); block = block[valid]; positions = positions[valid]
        if not len(block): continue
        context, future = block[:, :CONTEXT], block[:, CONTEXT:]
        changes = np.diff(context['close'][:, -61:], axis=1)
        sigma = np.sqrt((changes*changes).mean(axis=1))
        efficiency = abs(changes.sum(axis=1))/np.maximum(tick, abs(changes).sum(axis=1))
        features = np.column_stack([vectors(context, future, 4, tick), efficiency,
            sigma/context['close'][:, -1]*1e4])
        if not np.isfinite(features).all(): raise ValueError('Invalid regime feature vector')
        dest = slice(count, count+len(block)); x[dest] = features
        origins[dest] = rows['start_us'][positions]
        for name, h in HEADS.items():
            risk = np.maximum(2*tick, sigma*math.sqrt(h['horizon']))
            if name=='next_colour':
                change = future['close'][:, 9]-future['open'][:, 5]; band = tick
            else:
                change = future['close'][:, h['end_minutes']-1]-future['close'][:, 3]
                band = np.maximum(tick, h['neutral_sigma']*risk)
            targets[name][dest] = np.where(change>band, 2, np.where(change < -band, 0, 1))
            # A decision after minute four cannot fill at that minute's opening.
            path = future[:, 5:h['end_minutes']]
            scenarios[name][dest] = bracket_returns(*(path[k] for k in ('open', 'high', 'low', 'close')), risk)
            risks[name][dest] = risk/future['close'][:, 3]*1e4
        for j in (0, len(block)-1):
            causal = advanced_features(context[j], future[j, :4], tick)
            if not causal or not np.allclose(causal['values'], features[j, :65], rtol=1e-9, atol=1e-9):
                raise ValueError('Regime feature parity failed')
        count += len(block)
    return {'x': x[:count], 'origins': origins[:count], 'targets': {k:v[:count] for k,v in targets.items()},
        'scenario_returns': {k:v[:count] for k,v in scenarios.items()}, 'risk_bps': {k:v[:count] for k,v in risks.items()},
        'rejected_origins': rejected}


def regime_ids(x, volatility_cut, trend_cut=.35):
    return (x[:, 65]>=trend_cut).astype(int)*2+(x[:, 66]>=volatility_cut).astype(int)


def evaluation_mask(origins, span_minutes):
    """Balance UTC phases by day; drop boundary samples that would overlap."""
    import numpy as np
    stride = span_minutes//5; day = origins//86_400_000_000
    candidates = np.flatnonzero((origins//PARENT)%stride==day%stride)
    mask = np.zeros(len(origins), dtype=bool); previous = None
    for i in candidates:
        if previous is None or origins[i]-previous>=span_minutes*MINUTE:
            mask[i] = True; previous = origins[i]
    return mask
