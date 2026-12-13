"""Compare fixed Candlex long/flat strategies with the same capital and cost model."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
from statistics import pstdev
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.study_defensive_swing import checked, digest, sha, stamp, write
from scripts.study_extended_entries import read_frozen

INPUT = ROOT / 'artifacts/extended-entries-20261102'
PREVIOUS = ROOT / 'artifacts/paper-strategy-comparison-20261104/report.json'
COSTS = ROOT / 'artifacts/strategy-lab-20261102/specification.json'
DAY = 86_400_000_000
BAR = DAY // 6
SLEEVE = 2500
CAP = .50
RULES = tuple((family, days) for family in ('momentum', 'average', 'channel', 'trend_dip')
              for days in (10, 20, 40)) + (('mean_reversion', 10), ('mean_reversion', 20),
                                         ('consensus', 20), ('consensus_vol', 20))
SCENARIOS = {'base': (1, 0, 0), 'stress': (2, 1, .00015)}


def signals(bars, family, days):
    """One decision per completed UTC day, carried through the following day."""
    history = deque(maxlen=41)
    high = low = close = None
    count = 0
    active = False
    desired = 0.
    result = []
    for bar in bars:
        day = bar['start_us'] // DAY
        if close is not None and bar['start_us'] != close['end_us']:
            history.clear()
            high = low = close = None
            count = 0
            desired = 0.
            active = False
        if bar['start_us'] % DAY == 0:
            high, low, count = bar['high'], bar['low'], 1
        elif count:
            high, low = max(high, bar['high']), min(low, bar['low'])
            count += 1
        close = bar
        if bar['end_us'] // DAY != day and count == 6:
            current = bar['close']
            if len(history) >= days:
                prior = list(history)[-days:]
                closes = [row[0] for row in prior]
                momentum = current > closes[0]
                above_average = current > sum(closes) / days
                if family == 'channel':
                    active = (current >= min(row[2] for row in prior[-max(2, days//2):])
                              if active else current > max(row[1] for row in prior))
                elif family == 'momentum':
                    active = momentum
                elif family == 'average':
                    active = above_average
                elif family == 'trend_dip':
                    active = momentum and (current >= closes[-2] if active else current < closes[-2])
                elif family == 'mean_reversion':
                    average = sum(closes) / days
                    dispersion = pstdev(closes)
                    active = current < average if active else current < average - dispersion
                else:
                    active = momentum and above_average
                desired = CAP if active else 0.
                if active and family == 'consensus_vol':
                    returns = [math.log(b/a) for a,b in zip(closes, closes[1:]+[current])]
                    daily_vol = pstdev(returns)
                    if daily_vol:
                        desired *= min(1., .0125 / daily_vol)
            history.append((current, high, low))
            count = 0
        result.append(desired)
    return result


def simulate(bars, targets, start, end, cost, scenario):
    multiple, delay, carry = scenario
    cash, units = float(SLEEVE), 0.
    entry_count = 0
    marks = {}
    previous = None
    previous_target = None
    for i, b in enumerate(bars):
        at = b['start_us']
        if not start <= at < end:
            continue
        price = b['open']
        if previous:
            cash -= units * previous['open'] * carry * (at-previous['start_us'])/DAY
        index = i-1-delay
        fresh = index >= 0 and all(bars[j]['end_us']==bars[j+1]['start_us'] for j in range(index,i))
        target = targets[index] if fresh else 0.
        cost_per_unit = multiple * (max(price*cost['fee_per_side'], cost['costs']/2)
                                    + cost['spread']/2 + cost['slippage'])
        if target != previous_target:
            equity = cash + units * price
            desired_units = max(0., equity) * target / (price + cost_per_unit)
            change = desired_units - units
            cash -= change*price + abs(change)*cost_per_unit
            if units == 0 and change > 0:
                entry_count += 1
            units = desired_units
            previous_target = target
        marks[at] = cash + units * price
        previous = b
    if previous is None or previous['end_us'] != end:
        raise ValueError('Missing window end mark')
    price = previous['close']
    exit_cost = multiple * (max(price*cost['fee_per_side'], cost['costs']/2)
                            + cost['spread']/2 + cost['slippage'])
    cash -= units*previous['open']*carry*(end-previous['start_us'])/DAY
    marks[end] = cash + units*(price-exit_cost)
    return marks, entry_count


def account(series, features, start, end, costs, scenario):
    paths = {m: simulate(b, features[m], start, end, costs[m], scenario) for m,b in series.items()}
    times = sorted(set().union(*(p[0] for p in paths.values())))
    values = dict.fromkeys(paths, SLEEVE)
    peak = 2*SLEEVE
    drawdown = 0.
    for t in times:
        for market, (marks, _) in paths.items():
            if t in marks:
                values[market] = marks[t]
        equity = sum(values.values())
        peak = max(peak, equity)
        drawdown = max(drawdown, 1-equity/peak)
    return {'final_usd': equity, 'drawdown_pct': drawdown*100, 'market_final_usd': values,
            'entries': sum(n for _,n in paths.values())}


def run(dest):
    inv = json.loads((INPUT/'inputs.json').read_text())
    if digest(inv['inventory']) != inv['checksum']:
        raise ValueError('Input checksum mismatch')
    parent, cost_source = checked(PREVIOUS), checked(COSTS)
    start, end = map(stamp, parent['window_utc'])
    split = stamp('2026-07-01T00:00:00Z')
    # Liquidate the development portfolio on its final close; restart with cash at the split.
    spec = {'runner_sha256':sha(Path(__file__)), 'input_checksum':inv['checksum'], 'cost_checksum':cost_source['checksum'],
            'periods_us':[start,split,end], 'rules':RULES, 'controls':['cash','hold_half'],
            'scenarios':SCENARIOS,'sleeve_usd':SLEEVE,'entry_exposure_cap':CAP,
            'selection':'Select one rule by its worse ending balance across base and stress on development. Compare both scenarios after split.',
            'scope':'Same prior inspected native 4h bars. Signals use complete UTC days and enter next 4h open. Size cap at trade; exposure drifts between changes. Hypothetical funding stress. No independent holdout.'}
    spec['checksum']=digest(spec)
    dest.mkdir(parents=True, exist_ok=False)
    write(dest/'protocol.json', spec)
    series={m:read_frozen(INPUT,frames['4h']) for m,frames in inv['inventory'].items()}
    costs=cost_source['costs']
    table={}
    for family,days in (*RULES, ('cash',0), ('hold_half',0)):
        key=f'{family}-{days}' if days else family
        features={m:signals(b,family,days) if days else [CAP if family=='hold_half' else 0.]*len(b)
                  for m,b in series.items()}
        table[key]={'development':{k:account(series,features,start,split,costs,v) for k,v in SCENARIOS.items()}}
    winner=max((k for k in table if k not in spec['controls']),
               key=lambda k:min(v['final_usd'] for v in table[k]['development'].values()))
    for family,days in (*RULES, ('cash',0), ('hold_half',0)):
        key=f'{family}-{days}' if days else family
        features={m:signals(b,family,days) if days else [CAP if family=='hold_half' else 0.]*len(b)
                  for m,b in series.items()}
        table[key]['evaluation']={k:account(series,features,split,end,costs,v) for k,v in SCENARIOS.items()}
    report={'protocol_checksum':spec['checksum'],'development_selection':winner,'results':table}
    report['checksum']=digest(report)
    write(dest/'report.json',report)
    print('Selected:',winner)
    for k,v in sorted(table.items(),key=lambda kv:-kv[1]['evaluation']['base']['final_usd']):
        print(k, *(round(v[p][s]['final_usd'],2) for p in ('development','evaluation') for s in SCENARIOS),
              v['evaluation']['base']['entries'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    run(parser.parse_args().output)
