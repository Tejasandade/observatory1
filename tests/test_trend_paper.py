from types import SimpleNamespace as NS

from gold_observatory import trend_paper
from gold_observatory.models import Book


def test_trend_paper_uses_later_quote_and_preserves_one_fill(monkeypatch, tmp_path):
    p = trend_paper
    market = 'delta:PAXGUSD'
    day = 20000 * p.DAY
    now = day + 5_000_000
    monkeypatch.setattr(p, 'now_us', lambda: now)
    monkeypatch.setattr(p, 'evidence', lambda *args: {'as_of_us': now})

    def bar(t, close=100, receipt=None):
        return NS(payload=NS(start_us=t, end_us=t+p.BAR, complete=True, close=close),
                  received_us=receipt if receipt is not None else t+p.BAR, identity=lambda: str(t))

    bars = [bar(t, 110 if t == day-p.BAR else 100) for t in range(day-21*p.DAY, day, p.BAR)]
    assert p.closed_trend(bars, day, now)['long']
    assert p.closed_trend(bars[1:], day, now) is None
    assert p.closed_trend(bars[:-1] + [bar(day-p.BAR, 110, now+1)], day, now) is None

    def quote(at):
        return NS(instrument=market, event_us=at, received_us=at, historical=False,
                  identity=lambda: str(at), payload=Book(bids=[{'price': 109, 'size': 100}],
                  asks=[{'price': 110, 'size': 100}], coverage='full_book_checked', sequence=1, checksum=1))

    runtime = NS(engine=NS(series={(market, '4h'): bars}), broker_blocks=lambda: {})
    path = tmp_path / 'paper.sqlite3'
    paper = p.TrendPaper(path)
    paper.on_book(runtime, quote(now))
    assert paper.latest[market]['status'] == 'pending'
    paper.on_book(runtime, quote(now))
    assert paper.latest[market]['status'] == 'pending'
    paper.db.close()

    paper = p.TrendPaper(path)
    now += 1_000_000
    paper.on_book(runtime, quote(now))
    paper.on_book(runtime, quote(now))
    assert paper.latest[market]['status'] == 'paper_filled'
    assert abs(paper.latest[market]['cash'] - 1250) < 1e-6
    assert len(paper.snapshot()['recent_fills']) == 1
    paper.db.close()
