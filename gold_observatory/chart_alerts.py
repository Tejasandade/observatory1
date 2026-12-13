"""One-shot quote crossings; append-only lifecycle, never reconstructed from bars."""
import json
from uuid import uuid4
from typing import Literal

from pydantic import Field, model_validator
from .models import StrictModel, INSTRUMENTS, Quote, Book, now_us, canonical


def observed_quote(event):
    """Delta displayed top of book is a quote, never an executed trade."""
    if isinstance(event.payload, Quote):return event.payload
    if isinstance(event.payload, Book) and event.payload.bids and event.payload.asks:
        bid=max(level.price for level in event.payload.bids)
        ask=min(level.price for level in event.payload.asks)
        if bid<=ask:return Quote(bid=bid,ask=ask)
    return None


class AlertInput(StrictModel):
    instrument: str
    label: str = Field(min_length=1, max_length=80)
    price: float = Field(gt=0)
    basis: Literal['bid','ask','mid'] = 'bid'
    direction: Literal['up','down','either'] = 'either'

    @model_validator(mode='after')
    def market(self):
        if self.instrument not in INSTRUMENTS:
            raise ValueError('Unknown market')
        return self


class ChartAlerts:
    def __init__(self, store):
        self.store=store
        store.db.execute('CREATE TABLE IF NOT EXISTS chart_alerts(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT NOT NULL,body TEXT NOT NULL)')
        store.db.execute('CREATE INDEX IF NOT EXISTS chart_alerts_id ON chart_alerts(id,seq)')
        self.items={r['id']:r for r in self.rows() if r['status']=='armed'}
        self.previous={}

    def rows(self, instrument=None):
        rows=[json.loads(r[0]) for r in self.store.db.execute("SELECT body FROM chart_alerts WHERE seq IN (SELECT MAX(seq) FROM chart_alerts GROUP BY id) ORDER BY (json_extract(body,'$.status')='armed') DESC,seq DESC LIMIT 500")]
        return [r for r in rows if instrument is None or r['instrument']==instrument]

    def save(self, row):
        with self.store.db:
            self.store.db.execute('INSERT INTO chart_alerts(id,body) VALUES(?,?)',(row['id'],canonical(row)))

    def create(self, body, timestamp=None):
        if len(self.items)>=100:
            raise ValueError('Maximum 100 active workspace alerts')
        t=timestamp or now_us()
        row={**body,'id':str(uuid4()),'created_us':t,'updated_us':t,'status':'armed'}
        self.save(row);self.items[row['id']]=row
        return row

    def archive(self, identifier):
        row=next((r for r in self.rows() if r['id']==identifier),None)
        if row is None:return None
        row={**row,'status':'cancelled','updated_us':now_us()};self.save(row);self.items.pop(identifier,None)
        return row

    def observe(self,event,now=None):
        if observed_quote(event) is None or event.historical:return
        t=now or now_us()
        if not -5_000_000<=t-event.event_us<=15_000_000 or not 0<=t-event.received_us<=15_000_000:return
        market=event.instrument;previous=self.previous.get(market)
        if previous and event.event_us<=previous.event_us:return
        # Reset baseline after a gap/restart. Never imply a crossing we did not observe.
        self.previous[market]=event
        if not previous or event.received_us-previous.received_us>15_000_000:return
        for identifier,row in list(self.items.items()):
            if row['instrument']!=market or previous.received_us<row['created_us']:continue
            def value(e):
                q=observed_quote(e)
                return (q.bid+q.ask)/2 if row['basis']=='mid' else getattr(q,row['basis'])
            old,new=value(previous),value(event)
            up=old<row['price']<=new;down=old>row['price']>=new
            if row['direction'] in ('up','either') and up or row['direction'] in ('down','either') and down:
                updated={**row,'status':'triggered','updated_us':event.received_us,'quote_event_us':event.event_us,'quote_received_us':event.received_us,'observed_price':new,'crossing':'up' if up else 'down','event_id':event.identity()}
                self.save(updated);self.items.pop(identifier,None)

    def watches(self,rows,timestamp=None):
        t=timestamp or now_us();result={}
        for row in rows:
            e=self.previous.get(row['instrument']);q=observed_quote(e) if e else None
            fresh=bool(e and -5_000_000<=t-e.event_us<=15_000_000 and 0<=t-e.received_us<=15_000_000)
            price=((q.bid+q.ask)/2 if row['basis']=='mid' else getattr(q,row['basis'])) if q else None
            result[row['id']]={'price':price,'fresh':fresh,'baseline_ready':bool(fresh and e.received_us>=row['created_us']),'age_s':(t-e.received_us)/1e6 if e else None}
        return result
