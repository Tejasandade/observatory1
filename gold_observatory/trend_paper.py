"""Forward-only trend paper accounts and timestamped decision evidence."""
import json
import logging
from collections import defaultdict
import sqlite3
from types import SimpleNamespace

from .autonomous import quote_event
from .chart_patterns import current_chart
from .methodology import selected_leg
from .models import Book, canonical, now_us
from .signal_intelligence import entry_context

DAY = 86_400_000_000
BAR = DAY // 6
WINDOW = 120_000_000
MARKETS = {'delta:PAXGUSD': (.0001, 1.25, .1), 'delta:BTCUSD': (.0005, 120., .5)}
log = logging.getLogger(__name__)


def closed_trend(events, day, now):
    """Latest complete UTC day versus its 20 prior complete daily closes."""
    start = day - 21 * DAY
    bars = {e.payload.start_us: e for e in events
            if start <= e.payload.start_us < day and e.payload.complete
            and e.received_us <= now and e.payload.end_us <= day
            and e.payload.end_us - e.payload.start_us == BAR}
    if any(t not in bars for t in range(start, day, BAR)):
        return None
    closes = [bars[t].payload.close for t in range(start + DAY - BAR, day, DAY)]
    average = sum(closes[:-1]) / 20
    return {'close': closes[-1], 'prior_mean': average, 'long': closes[-1] > average,
            'input_ids': [bars[t].identity() for t in sorted(bars)]}


def time_profile(rows, now):
    """Estimated TPO from the ranges of paired, completed 15m bars."""
    cutoff = now // DAY * DAY - DAY
    bars = {e.payload.start_us: e.payload for e in rows if cutoff <= e.payload.start_us < cutoff + DAY and e.payload.complete
            and e.payload.end_us <= cutoff + DAY and e.received_us <= now}
    step = DAY // 96
    if any(t not in bars for t in range(cutoff, cutoff+DAY, step)):
        return {'status': 'unavailable', 'reason': 'Prior UTC day has missing 15m bars'}
    ranges = [(min(bars[t].low, bars[t+step].low), max(bars[t].high, bars[t+step].high))
              for t in range(cutoff, cutoff+DAY, 2*step)]
    low, high = min(x[0] for x in ranges), max(x[1] for x in ranges)
    width = (high-low)/64
    if width <= 0:
        return {'status': 'unavailable', 'reason': 'Prior day has no price range'}
    counts = [sum(a <= low+(i+.5)*width <= b for a,b in ranges) for i in range(64)]
    return {'status': 'estimated', 'basis': 'Completed 30m ranges inferred from 15m candles',
            'day_us': cutoff, 'low': low, 'bin_width': width, 'counts': counts}


def evidence(runtime, market, event, now):
    engine = runtime.engine
    context = entry_context(engine, market, '4h', 'long', now)
    zones = {}
    for frame in ('15m', '1h', '4h', '1d'):
        rows = [e for e in engine.series.get((market, frame), [])
                if e.received_us <= now and e.payload.end_us <= now]
        zones[frame] = current_chart(rows, market, frame, zone_limit=8)['zones'] if rows else []
    visible_series = {key: [e for e in rows if e.received_us <= now and e.payload.end_us <= now]
                      for key, rows in engine.series.items() if key[0] == market}
    levels = [r for r in runtime.store.levels() if r.get('instrument') == market
              and r.get('status') == 'active' and r['created_us'] <= now][:16]
    drawings = [r for r in runtime.store.drawings() if r.get('instrument') == market
                and r.get('status') == 'active' and r['created_us'] <= now]
    leg = next((r for r in drawings if r.get('kind') == 'leg'
                and all(a.get('time_us', now+1) <= now for a in r.get('anchors', []))), None)
    methodology = selected_leg(SimpleNamespace(series=visible_series), market, leg) if leg else None
    if methodology:
        methodology = {**methodology, 'zones': methodology.get('zones', [])[:12]}
    book = event.payload
    bid_depth = sum(x.size for x in book.bids[:5])
    ask_depth = sum(x.size for x in book.asks[:5])
    flow = runtime.trade_flow.snapshot(market, '5m', MARKETS[market][2], limit=12, now=now)
    buckets = [b for b in flow['bars'] if b['end_us'] <= now]
    histogram = defaultdict(float)
    for bar in buckets:
        for cell in bar.get('cells', []):
            histogram[cell['price']] += cell.get('buy', 0) + cell.get('sell', 0) + cell.get('unknown', 0)
    oi = [r for r in runtime.oi.get((market, '4h'), []) if r.get('received_us', now+1) <= now]
    return {
        'as_of_us': now, 'context': context, 'fvg_and_ob_proxies': zones,
        'dom': {'event_id': event.identity(), 'event_us': event.event_us, 'received_us': event.received_us,
                'coverage': book.coverage, 'top5_bid': bid_depth, 'top5_ask': ask_depth,
                'imbalance': (bid_depth-ask_depth)/(bid_depth+ask_depth)},
        'order_flow': {'coverage': flow.get('coverage'), 'gaps': flow.get('gaps', [])[:12],
                       'last_receipt_us': flow.get('last_receipt_us'),
                       'captured_cvd': sum(b['delta'] for b in buckets) if buckets else None,
                       'footprint': [{**b, 'cells': b.get('cells', [])[:32]} for b in buckets[-3:]],
                       'volume_profile': sorted(histogram.items(), key=lambda p: -p[1])[:12]},
        'open_interest': oi[-2:],
        'liquidity': {'basis': 'Observed displayed depth; orders may change or cancel',
                      'bids': [x.model_dump() for x in book.bids[:8]],
                      'asks': [x.model_dump() for x in book.asks[:8]]},
        'shared_custom_levels': levels, 'latest_shared_ab_leg': methodology,
        'market_profile_tpo': time_profile(visible_series.get((market, '15m'), []), now),
        'unavailable': {
            'smc_ict_chart_overlays': 'Chart-only annotations are not timestamped server features. Server FVG and origin proxies are recorded above.',
            'news_sentiment': 'Known releases and headlines are recorded in context. No validated sentiment score.',
        },
    }


class TrendPaper:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=2)
        self.db.execute('''CREATE TABLE IF NOT EXISTS trend_days(
            market TEXT, day INTEGER, body TEXT NOT NULL, PRIMARY KEY(market, day))''')
        self.db.commit()
        self.latest = {market: json.loads(row[0]) for market in MARKETS
                       if (row := self.db.execute(
                           'SELECT body FROM trend_days WHERE market=? ORDER BY day DESC LIMIT 1',
                           (market,)).fetchone())}
        self.error = None
        from .central_paper import CentralPaper
        self.central = CentralPaper(self.db)

    def save(self, row):
        with self.db:
            self.db.execute('''INSERT INTO trend_days VALUES(?,?,?)
                ON CONFLICT(market, day) DO UPDATE SET body=excluded.body''',
                (row['market'], row['day_us'], canonical(row)))
        self.latest[row['market']] = row

    def on_book(self, runtime, event):
        market = event.instrument
        if market not in MARKETS or not isinstance(event.payload, Book) or event.payload.coverage != 'full_book_checked':
            return
        now = now_us()
        day = now // DAY * DAY
        if now - day > WINDOW:
            return
        previous = self.latest.get(market)
        if previous and (previous['day_us'] > day or
                         previous['day_us'] == day and previous['status'] != 'pending'):
            return
        quote = quote_event(event, now)
        if not quote or not 0 < quote['bid'] <= quote['ask'] or runtime.broker_blocks().get(market):
            return
        if not previous or previous['day_us'] < day:
            decision = closed_trend(runtime.engine.series.get((market, '4h'), []), day, now)
            if decision is None:
                return
            cash, units = (previous['cash'], previous['units']) if previous else (2500., 0.)
            try:
                context = evidence(runtime, market, event, now)
            except Exception:
                log.exception('Trend paper context capture failed')
                context = {'as_of_us': now, 'status': 'unavailable', 'reason': 'Context capture failed'}
            self.save({'market': market, 'day_us': day, 'decided_us': now,
                       'cash': cash, 'units': units, 'decision': decision, 'evidence': context,
                       'status': 'pending' if decision['long'] != (units > 0) else 'held'})
            return
        if min(quote['event_us'], quote['received_us']) <= previous['decided_us']:
            return
        cash, units = previous['cash'], previous['units']
        rate, floor, slip = MARKETS[market]
        buy = previous['decision']['long']
        price = quote['ask'] + slip if buy else quote['bid'] - slip
        if price <= 0:
            return
        cost = max(rate * 1.18 * price, floor / 2)
        quantity = cash * .5 / (price + cost) if buy else units
        cash += (-1 if buy else 1) * quantity * price - quantity * cost
        self.save({**previous, 'cash': cash, 'units': quantity if buy else 0.,
                   'status': 'paper_filled', 'fill': {'side': 'buy' if buy else 'sell',
                       'at_us': now, 'price': price, 'quantity': quantity,
                       'cost_usd': quantity * cost, 'quote': quote}})

    def snapshot(self):
        now = now_us()
        latest = {market: {**row, 'status': 'entry_window_missed'}
                  if row['status'] == 'pending' and now-row['day_us'] > WINDOW else row
                  for market,row in self.latest.items()}
        return {'status': 'tracking' if latest else 'waiting_for_next_complete_utc_day',
                'initial_usd': 5000, 'error': self.error, 'latest': latest,
                'mode': 'independent_paper', 'central_selector': self.central.snapshot(), 'funding': 'Unverified and excluded',
                'recent_fills': [row['fill'] | {'market': row['market'], 'day_us': row['day_us']}
                                 for body, in self.db.execute('SELECT body FROM trend_days ORDER BY day DESC LIMIT 60')
                                 if (row := json.loads(body)).get('fill')]}
