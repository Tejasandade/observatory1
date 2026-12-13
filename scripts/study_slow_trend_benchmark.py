"""Evaluate a fixed 20-day directional benchmark on frozen native candles."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.models import digest
from scripts.study_defensive_swing import checked, sha, write
from scripts.study_extended_entries import read_frozen

DAY = 86_400_000_000
SOURCE = ROOT / 'artifacts/extended-entries-20261102'
DEST = ROOT / 'artifacts/slow-trend-benchmark-20261104-v2'


def evaluate(bars, lookback, fee, friction, delay, carry, trend, start):
    cash, units, peak, drawdown = 1., 0., 1., 0.
    transactions = 0
    last = len(bars) - 1
    for i in range(start, len(bars)):
        price = bars[i]['open']
        if units and i > start:
            cash -= units * bars[i-1]['open'] * carry * (bars[i]['start_us'] - bars[i-1]['start_us']) / DAY
        signal = i - 1 - delay
        older = signal - lookback
        valid = older >= 0 and bars[signal]['end_us'] - bars[older]['end_us'] == 20 * DAY
        desired = i < last and (not trend or valid and bars[signal]['close'] > bars[older]['close'])
        cost = price * fee + friction
        if desired and not units:
            units = cash / (price + cost)
            cash = 0.
            transactions += 1
        elif units and not desired:
            cash += units * (price - cost)
            units = 0.
            transactions += 1
        value = cash + units * price
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    return {'net_return': cash - 1, 'max_drawdown': drawdown, 'transactions': transactions}


def main():
    DEST.mkdir(exist_ok=True)
    inv = json.loads((SOURCE / 'inputs.json').read_text())
    assert digest(inv['inventory']) == inv['checksum']
    lab = checked(ROOT / 'artifacts/strategy-lab-20261102/specification.json')
    spec = {'input_checksum': inv['checksum'], 'cost_source': lab['checksum'],
            'runner_sha256': sha(Path(__file__)),
            'rule': 'Long when return over 20 completed days is positive, otherwise flat. Compare same-window buy and hold.',
            'scenarios': {'base': [1, 0, 0], 'stress': [2, 1, .00015]},
            'cost_model': 'Add per-side fees to half spread and slippage. Stress doubles those costs, delays one extra bar, and charges 1.5 bps/day adverse carry.',
            'scope': 'Previously inspected native 4h and 1d history. Signal at completed close, fill on next available open. Trend goes flat if lookback has gaps. One-times notional, hypothetical fees, friction and adverse carry.'}
    spec['checksum'] = digest(spec)
    write(DEST / 'protocol.json', spec)
    results = {}
    for market, frames in inv['inventory'].items():
        for frame, lookback in [('4h', 120), ('1d', 20)]:
            bars = read_frozen(SOURCE, frames[frame])
            cost = lab['costs'][market]
            start = lookback + 2
            for name, (multiple, delay, carry) in spec['scenarios'].items():
                friction = cost['spread'] / 2 + cost['slippage']
                fee = cost['fee_per_side']
                results[f'{market}/{frame}/{name}'] = {
                    'bars': len(bars),
                    'trend': evaluate(bars, lookback, multiple*fee, multiple*friction, delay, carry, True, start),
                    'hold': evaluate(bars, lookback, multiple*fee, multiple*friction, delay, carry, False, start),
                }
    report = {'protocol_checksum': spec['checksum'], 'results': results}
    report['checksum'] = digest(report)
    write(DEST / 'report.json', report)
    print(json.dumps(results))


if __name__ == '__main__':
    main()
