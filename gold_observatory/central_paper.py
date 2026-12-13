"""Common Candlex paper proposals and a conservative as-of selector."""
from collections import defaultdict
import logging
import math
from dataclasses import dataclass

from .strategy_lab import Expert, signal

DAY = 86_400_000_000
BAR = DAY // 6
STRATEGIES = ('daily_average', 'breakout', 'failed_break', 'trend_pullback')
MIN_RESOLVED = 12
MIN_COVERAGE = .8
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Proposal:
    strategy: str
    side: int
    regime: str
    signal_us: int
    atr: float
    holding: int = 12


def proposals(bars, index, context):
    """Evaluate all producers using the same closed bar and prior context."""
    if not context or context['atr'] <= 0:
        return []
    bar = bars[index]
    at = bar['end_us']
    found = []
    if at % DAY == 0 and index >= 125:
        window = bars[index-125:index+1]
        if all(b['end_us'] == at-(125-i)*BAR and b['end_us']-b['start_us'] == BAR
               for i,b in enumerate(window)):
            closes = [b['close'] for b in window[5::6]]
            if closes[-1] > sum(closes[:-1])/20:
                found.append(Proposal('daily_average', 1, context['regime'], at, context['atr']))
    for name in STRATEGIES[1:]:
        side = signal(Expert(name, 60, 12), bar, context)
        if side:
            found.append(Proposal(name, side, context['regime'], at, context['atr']))
    return found


def select(candidates, history, decision_us):
    """Rank only net results known by decision time for the same market and regime."""
    groups = defaultdict(list)
    for row in history:
        if row['exit_us'] <= decision_us:
            groups[(row['market'], row['regime'], row['strategy'])].append(row)
    passed = []
    checks = []
    for candidate in candidates:
        rows = groups[(candidate['market'], candidate['regime'], candidate['strategy'])]
        resolved = sum(row['net_r'] is not None for row in rows)
        coverage = resolved/len(rows) if rows else 0.
        mean = sum(row['conservative_r'] for row in rows)/len(rows) if rows else None
        if resolved < MIN_RESOLVED:
            reason = 'insufficient_resolved_history'
        elif coverage < MIN_COVERAGE:
            reason = 'insufficient_outcome_coverage'
        elif mean <= 0:
            reason = 'nonpositive_after_cost_history'
        else:
            reason = 'eligible_for_paper_selection'
            passed.append((mean, candidate))
        checks.append({'strategy': candidate['strategy'], 'side': candidate['side'],
                       'resolved': resolved, 'coverage': coverage, 'mean_net_r': mean, 'reason': reason})
    if len({c['side'] for _,c in passed}) > 1:
        return None, 'opposing_qualified_proposals', checks
    if not passed:
        return None, 'no_evidence_qualified_proposal', checks
    winner = max(passed, key=lambda pair: (pair[0], pair[1]['strategy']))[1]
    return winner, 'selected_for_paper', checks

class CentralPaper:
    """Persistent per-strategy and central shadow accounts on checked books."""

    def __init__(self, db):
        import json
        self.db = db
        self.pending = {}
        self.last_quote = {}
        db.executescript('''
            CREATE TABLE IF NOT EXISTS central_paper_decisions(
                market TEXT, signal_us INTEGER, body TEXT NOT NULL, PRIMARY KEY(market, signal_us));
            CREATE TABLE IF NOT EXISTS central_paper_trades(
                id INTEGER PRIMARY KEY, market TEXT, account TEXT, signal_us INTEGER, body TEXT NOT NULL,
                UNIQUE(market, account, signal_us));
        ''')
        self.last_decision = dict(db.execute('SELECT market, MAX(signal_us) FROM central_paper_decisions GROUP BY market'))
        self.positions = {}
        self.history = []
        self.balances = defaultdict(lambda: 2500.)
        for identifier, body in db.execute('SELECT id, body FROM central_paper_trades ORDER BY id'):
            row = json.loads(body)
            key = (row['market'], row['account'])
            if row['exit_us'] is None:
                self.positions[key] = (identifier, row)
            else:
                self.history.append(row)
                self.balances[key] += row['pnl_usd']

    def on_book(self, runtime, event):
        from dataclasses import asdict
        from .autonomous import quote_event
        from .models import Book, canonical, now_us
        from .strategy_lab import PARAMETERS, adverse_grid, contexts
        from .trend_paper import MARKETS, WINDOW, evidence

        market = event.instrument
        if market not in MARKETS or not isinstance(event.payload, Book) or event.payload.coverage != 'full_book_checked':
            return
        now = now_us()
        quote = quote_event(event, now)
        if not quote or not 0 < quote['bid'] < quote['ask']:
            return
        last = self.last_quote.get(market)
        if last is not None and event.event_us <= last:
            return
        self.last_quote[market] = event.event_us
        rate, floor, slip = MARKETS[market]
        tick = runtime.products.get(market, {}).get('tick_size')
        if not tick or tick <= 0:
            return

        for key, (identifier, row) in list(self.positions.items()):
            if key[0] != market:
                continue
            side = row['side']
            quote_price = quote['bid'] if side > 0 else quote['ask']
            unknown = last is None or event.event_us - last > 15_000_000
            stop_hit = side * (quote_price-row['stop']) <= 0
            target_hit = side * (quote_price-row['target']) >= 0
            if not (unknown or stop_hit or target_hit or now >= row['hold_until_us']):
                continue
            if unknown:
                net_r = None
            else:
                fill = adverse_grid(quote_price - side*slip, tick, -side)
                fees = max(floor, rate*1.18*(row['entry']+fill))
                net_r = (side*(fill-row['entry'])-fees)/row['denominator']
            conservative = net_r if net_r is not None else -1.
            closed = {**row, 'exit_us': now, 'net_r': net_r, 'conservative_r': conservative,
                      'pnl_usd': conservative*row['denominator']*row['quantity'],
                      'outcome': 'unknown_gap_or_restart' if unknown else 'stop' if stop_hit else 'target' if target_hit else 'time'}
            with self.db:
                self.db.execute('UPDATE central_paper_trades SET body=? WHERE id=?', (canonical(closed), identifier))
            del self.positions[key]
            self.history.append(closed)
            self.balances[key] += closed['pnl_usd']

        slot = now//BAR*BAR
        if now-slot > WINDOW or self.last_decision.get(market, 0) >= slot or runtime.broker_blocks().get(market):
            return
        pending = self.pending.get(market)
        if not pending or pending[0] != slot:
            bars = [e.payload.model_dump() for e in runtime.engine.series.get((market, '4h'), [])[-140:]
                    if e.received_us <= now and e.payload.complete and e.payload.end_us <= slot]
            if not bars or bars[-1]['end_us'] != slot:
                return
            found = proposals(bars, len(bars)-1, contexts(bars)[-1])
            context = None
            if found:
                try:
                    context = evidence(runtime, market, event, now)
                except Exception:
                    log.exception('Central paper context capture failed')
                    context = {'as_of_us': now, 'status': 'unavailable', 'reason': 'Context capture failed'}
            self.pending[market] = (slot, now, found, context)
            return
        _, decided, found, context = pending
        if min(event.event_us, event.received_us) <= decided:
            return
        qualified = []
        blocked = []
        for proposal in found:
            side = proposal.side
            entry = adverse_grid((quote['ask'] if side > 0 else quote['bid'])+side*slip, tick, side)
            risk = math.ceil(PARAMETERS['stop_atr']*proposal.atr/tick)*tick
            fee = max(floor, 2*entry*rate*1.18)
            stop = entry-side*risk
            target = entry+side*risk*PARAMETERS['target_r']
            if (risk < 3*tick or min(entry, stop, target) <= 0
                    or (fee+quote['spread']+2*slip)/risk > PARAMETERS['maximum_cost_risk']):
                blocked.append({'strategy': proposal.strategy, 'reason': 'cost_or_geometry'})
                continue
            qualified.append({**asdict(proposal), 'market': market,'entry':entry,'entry_us':now,
                              'stop':stop,'target':target,'denominator':risk+fee+slip+tick,
                              'hold_until_us':now+proposal.holding*BAR, 'quote_id':event.identity(),
                              'exit_us':None})
        choice, reason, checks = select(qualified, [r for r in self.history if r['account'] != 'central'], now)
        if not found:
            reason = 'no_strategy_proposal'
        elif not qualified:
            reason = 'all_proposals_blocked'
        if (market, 'central') in self.positions:
            choice, reason = None, 'paper_position_open'
        candidates = [(r['strategy'],r) for r in qualified]
        if choice:
            candidates.append(('central',choice))
        decision = {'market':market,'signal_us':slot,'evaluated_us':now,'status':reason,
                    'selected':choice['strategy'] if choice else None, 'checks':checks,
                    'blocked':blocked,'proposals':[asdict(p) for p in found], 'evidence':context}
        opened = {}
        with self.db:
            for account, row in candidates:
                key = (market,account)
                equity = self.balances[key]
                if key in self.positions or equity <= 0:
                    continue
                quantity = min(equity*.01/row['denominator'],equity/row['entry'])
                body = {**row,'account':account,'quantity':quantity}
                cursor = self.db.execute('INSERT INTO central_paper_trades(market,account,signal_us,body) VALUES(?,?,?,?)',
                                         (market,account,slot,canonical(body)))
                opened[key] = (cursor.lastrowid,body)
            self.db.execute('INSERT INTO central_paper_decisions VALUES(?,?,?)', (market,slot,canonical(decision)))
        self.positions.update(opened)
        self.last_decision[market] = slot
        self.pending.pop(market,None)

    def snapshot(self):
        import json
        return {'mode':'independent_paper', 'initial_usd_per_account':5000,
                'strategies':STRATEGIES,
                'balances': [{'market': m, 'account': k, 'modeled_balance_usd': self.balances[(m,k)]}
                             for m in ('delta:PAXGUSD','delta:BTCUSD') for k in (*STRATEGIES,'central')],
                'open_positions': [row for _,row in self.positions.values()],
                'recent_closed': sorted(self.history, key=lambda row: row['exit_us'], reverse=True)[:20],
                'recent_decisions': [json.loads(row[0]) for row in self.db.execute(
                    'SELECT body FROM central_paper_decisions ORDER BY signal_us DESC LIMIT 20')]}
