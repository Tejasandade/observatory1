"""Audit recorded reclaim entry gates and replay reclaim watches in isolation."""
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gold_observatory.breakout_admission import portfolio, score
from scripts.study_defensive_swing import checked, digest, sha, write
from scripts.study_quote_retests import START, SPLIT, END, FRAMES
from scripts.study_watch_recovery import MINUTE, simulate

DEST = ROOT / 'artifacts/reclaim-watch-study-20261103'
FAMILY = 'failed_break_reclaim'


def open_readonly(name):
    db = sqlite3.connect((ROOT / 'data' / name).as_uri() + '?mode=ro', uri=True)
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA cache_size=-4096')
    return db


def blocker(state):
    reason = state.get('reason', '').lower()
    stage = state['stage']
    if stage == 'suspended':
        return 'feed_clock_or_restart'
    if stage == 'invalidated':
        return 'structural_invalidation'
    if 'permitted' in reason and 'band' in reason:
        return 'price_outside_entry_band'
    if stage == 'risk_blocked':
        if 'spread' in reason:
            return 'spread'
        if 'cost' in reason:
            return 'missing_cost_profile'
        if 'r:r' in reason:
            return 'net_reward_to_risk'
        return 'structural_risk_or_price_grid'
    if stage == 'expired':
        return 'entry_window_expired' if state.get('confirmed_us') else 'confirmation_window_expired'
    return None


def summarize(states, policy_rows, objective):
    first, last = states[0], states[-1]
    confirmed = next((s for s in states if s.get('confirmed_us')), None)
    entered = next((s for s in states if s.get('paper')), None)
    # Before confirmation, pending states describe the expected wait.
    # Preserve the actual decisive transition separately from that wait.
    assessments = [s for s in states if s.get('confirmed_us')] if confirmed else states
    first_block = next((s for s in assessments if blocker(s)), None)
    quote_assessed = any((s.get('geometry') or {}).get('quote_received_us', 0) > s.get('confirmed_us', END)
                         for s in assessments if s.get('confirmed_us'))
    if entered:
        outcome = 'paper_entered'
    elif first_block:
        outcome = blocker(first_block)
    elif confirmed:
        outcome = 'no_recorded_entry_blocker'
    else:
        outcome = 'confirmation_not_recorded'
    paper = last.get('paper') or {}
    return {'id': first['id'], 'market': first['instrument'], 'frame': first['timeframe'],
            'created_us': first['created_us'], 'confirmed_us': confirmed and confirmed['confirmed_us'],
            'first_blocker': outcome,
            'first_blocker_reason': first_block and not entered and first_block.get('reason') or None,
            'first_blocker_us': first_block and not entered and first_block.get('updated_us') or None,
            'last_stage': last['stage'], 'last_reason': last.get('reason'),
            'post_confirmation_quote_assessed': quote_assessed,
            'paper_entry_us': paper.get('entry_us'), 'paper_net_r': paper.get('net_r'),
            'owner_policy_audits': policy_rows, 'objective_before_entry': objective}


def main():
    DEST.mkdir(exist_ok=True)
    parent = checked(ROOT / 'artifacts/breakout-admission-20261102-v1_1/protocol.json')
    spec = {'runner_sha256': sha(Path(__file__)), 'simulator_sha256': sha(ROOT / 'scripts/study_watch_recovery.py'),
            'cost_protocol': parent['checksum'], 'periods': [START, SPLIT, END], 'family': FAMILY,
            'rule': 'Audit saved independent Delta reclaim watches across all recorded frames. Compare immediate and recovery entry on 5m/15m/1h with archived one-minute candles, modeled costs and original stop and target.',
            'scope': 'Previously inspected history. Recovery routes may enter before actual engine confirmation. Account checks are observed separately and are not simulated. Missing audit rows are unknown.',
            'execution_enabled': False}
    spec['checksum'] = digest(spec)
    write(DEST / 'protocol.json', spec)

    with closing(open_readonly('observatory.sqlite3')) as db:
        histories = defaultdict(list)
        db.execute('BEGIN')
        for raw, in db.execute('SELECT body FROM autonomous_updates WHERE updated_us>=? AND updated_us<? ORDER BY seq', (START, END)):
            state = json.loads(raw)
            if state['family'] == FAMILY and START <= state['created_us'] < END and state['instrument'] in parent['products']:
                histories[state['id']].append(state)

    policy = defaultdict(list)
    objectives = {}
    with closing(open_readonly('workspace.sqlite3')) as db:
        tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'signal_decision_audit' in tables:
            for phase, at, raw in db.execute("SELECT phase,assessed_us,body FROM signal_decision_audit WHERE owner='owner' AND assessed_us>=? AND assessed_us<? ORDER BY assessed_us,seq", (START, END)):
                row = json.loads(raw)
                if row.get('source_id') in histories:
                    policy[row['source_id']].append({'phase': phase, 'at': at, 'state': row.get('state'),
                                                    'account_reasons': row.get('account_reasons', [])})
        if 'watch_objective_observations' in tables:
            for identifier, observed in db.execute('SELECT source_id,observed_us FROM watch_objective_observations WHERE observed_us<?', (END,)):
                if identifier in histories:
                    objectives[identifier] = observed

    watches = [summarize(states, policy[identifier], objectives.get(identifier))
               for identifier, states in histories.items()]
    audit = {'protocol_checksum': spec['checksum'], 'watches': watches,
             'first_blockers': Counter(w['first_blocker'] for w in watches),
             'confirmed': sum(w['confirmed_us'] is not None for w in watches),
             'account_audit_coverage': len(policy.keys() & {w['id'] for w in watches if w['owner_policy_audits']}),
             'observed_objectives': len(objectives)}
    audit['checksum'] = digest(audit)
    write(DEST / 'audit.json', audit)
    print(json.dumps({k: v for k, v in audit.items() if k != 'watches'}), flush=True)

    outcomes = defaultdict(list)
    with closing(open_readonly('observatory.sqlite3')) as db:
        for market, product in parent['products'].items():
            candles = {}
            for raw, in db.execute("""SELECT body FROM events INDEXED BY candle_history
                WHERE instrument=? AND kind='candle' AND json_extract(body,'$.payload.timeframe')='1m'
                AND event_us BETWEEN ? AND ? ORDER BY event_us,seq""", (market, START, END)):
                bar = json.loads(raw)['payload']
                if bar['complete'] and bar['end_us'] - bar['start_us'] == MINUTE:
                    candles[bar['start_us']] = bar
            for states in histories.values():
                source = states[0]
                if source['instrument'] != market or source['timeframe'] not in FRAMES:
                    continue
                period, end = ('first', SPLIT) if source['created_us'] < SPLIT else ('later', END)
                for route in ('immediate', 'recovery'):
                    for stress in (False, True):
                        key = (period, route, 'stress' if stress else 'base')
                        outcomes[key].append({'source_id': source['id'], **simulate(source, candles, product, end, route, stress)})
            print(f'Finished {market} with {len(candles)} archived candles', flush=True)

    results = {}
    for key, rows in outcomes.items():
        lo, hi = (START, SPLIT) if key[0] == 'first' else (SPLIT, END)
        trades, overlaps = portfolio([r for r in rows if 'entry_us' in r])
        results['_'.join(key)] = {'watch_outcomes': Counter(r['status'] for r in rows),
                                  'trade_outcomes': Counter(r['status'] for r in trades),
                                  'overlaps': overlaps, 'trades': trades, 'score': score(trades, lo, hi)}
    report = {'protocol_checksum': spec['checksum'], 'audit_checksum': audit['checksum'], 'results': results}
    report['checksum'] = digest(report)
    write(DEST / 'replay.json', report)
    print(json.dumps({k: [v['trade_outcomes'], v['score']['sum_net_r']] for k, v in results.items()}))


if __name__ == '__main__':
    main()
