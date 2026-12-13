"""Replay four independent producers and the Candlex central paper selector."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gold_observatory.central_paper import STRATEGIES, proposals, select
from gold_observatory.strategy_lab import Expert, SCENARIOS, contexts, path
from scripts.run_paper_strategy_comparison import INPUT, COSTS, MARKETS, account
from scripts.study_defensive_swing import checked, digest, sha, stamp, write
from scripts.study_extended_entries import read_frozen

DEST = ROOT / 'artifacts/central-paper-comparison-20261104-v2'


def replay(series, features, costs, start, split, end, scenario):
    by_strategy = {k: defaultdict(list) for k in STRATEGIES}
    selector = defaultdict(list)
    decisions = []
    for market in MARKETS:
        bars = series[market]
        first = bisect_left([b['start_us'] for b in bars], start)
        last = bisect_right([b['end_us'] for b in bars], end)
        busy = dict.fromkeys(STRATEGIES, 0)
        selected_until = 0
        history = []
        for i in range(first, last-1):
            at = bars[i]['end_us']
            group = []
            for p in proposals(bars, i, features[market][i]):
                expert = Expert(p.strategy, 60, p.holding)
                row, reason = path(bars, features[market], i, expert, p.side, costs[market], scenario, last)
                if row is None:
                    if at >= split:
                        decisions.append({'market': market,'signal_us': at,'strategy': p.strategy,'status': reason})
                    continue
                row.update(market=market, strategy=p.strategy)
                if busy[p.strategy] <= at:
                    busy[p.strategy] = row['exit_us']
                    history.append(row)
                    if at >= split:
                        by_strategy[p.strategy][market].append(row)
                group.append(row)
            if at < split or not group:
                continue
            if selected_until > at:
                decisions.append({'market': market,'signal_us': at,'status': 'paper_position_open'})
                continue
            choice, reason, checks = select(group, history, at)
            if choice:
                selector[market].append(choice)
                selected_until = choice['exit_us']
            decisions.append({'market': market,'signal_us': at,'status': reason,
                              'selected': choice['strategy'] if choice else None, 'checks': checks,
                              'quote_assessment_us': group[0]['entry_us']})
    models = {}
    for key, ledger in {**by_strategy, 'central': selector}.items():
        models[key] = account({market: ledger[market] for market in MARKETS})[0]
    return {'models': models, 'decision_counts': Counter(r['status'] for r in decisions), 'decisions': decisions}


def main():
    parent = checked(ROOT / 'artifacts/expanded-strategy-comparison-20261104/protocol.json')
    start, split, end = parent['periods_us']
    cost = checked(COSTS)
    inv = json.loads((INPUT / 'inputs.json').read_text())
    assert digest(inv['inventory']) == inv['checksum']
    series = {m: read_frozen(INPUT, inv['inventory'][m]['4h']) for m in MARKETS}
    ctx = {m: contexts(b) for m,b in series.items()}
    spec = {'runner_sha256':sha(Path(__file__)), 'selector_sha256':sha(ROOT/'gold_observatory/central_paper.py'),
            'input_checksum':inv['checksum'],'cost_checksum':cost['checksum'],'periods_us':[start,split,end],
            'scope':'4h native paper replay, $2500 per market. All proposals share ATR exits, risk sizing and costs. Daily average supplies direction at UTC close; its exit rule here differs from the long/flat benchmark. Reused historical dates.',
            'scenarios': SCENARIOS, 'strategy_names':STRATEGIES}
    spec['checksum'] = digest(spec)
    DEST.mkdir(exist_ok=False)
    write(DEST/'protocol.json',spec)
    outcomes={name: replay(series, ctx, cost['costs'], start, split, end, scenario)
              for name,scenario in SCENARIOS.items()}
    report={'protocol_checksum':spec['checksum'],'scenarios':outcomes}
    report['checksum']=digest(report)
    write(DEST/'report.json',report)
    for name,row in outcomes.items():
        print(name,dict(row['decision_counts']),
              {k:(round(v['final_usd'],2),v['trades']) for k,v in row['models'].items()})


if __name__ == '__main__':
    main()
