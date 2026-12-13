"""Observed watch-objective completion, separate from frozen experiment states.

No backfilled entries or wins. The adapter delegates the original producer
unchanged and records an operational observation after eligible live quotes.
"""
import json
import math

from .autonomous import TERMINAL, quote_event
from .models import digest

VERSION='watch-objective-observation-v1'
MESSAGE='Objective observed before any entry. This watch is over for new entries; no trade or profit was recorded. A new setup is required.'


class WatchLifecycle:
    def __init__(self,workspace):
        self.workspace=workspace;self.notify=None;self.last_error=None
        with workspace.lock,workspace.db:
            workspace.db.execute('''CREATE TABLE IF NOT EXISTS watch_objective_observations(
                source_id TEXT PRIMARY KEY, observed_us INTEGER NOT NULL, body TEXT NOT NULL)''')
        with workspace.lock:
            self.rows={i:json.loads(raw) for i,raw in workspace.db.execute(
                'SELECT source_id,body FROM watch_objective_observations ORDER BY observed_us DESC LIMIT 10000')}

    def get(self,source,now):
        row=self.rows.get(source.get('source_id',source.get('id')))
        return row if row and row['observed_us']<=now else None

    def observe(self,source,quote,now):
        if (source.get('origin')=='client_thesis' or source.get('paper') or source.get('stage') in TERMINAL
                or source.get('id') in self.rows or source.get('side') not in ('long','short')):return None
        target=(source.get('plan') or {}).get('target');created=source.get('created_us')
        if not all(type(v) in (float,int) and math.isfinite(v) for v in (target,created,quote.get('bid'),quote.get('ask'),quote.get('event_us'),quote.get('received_us'))):return None
        if (not quote.get('input_event_id') or not 0<quote['bid']<=quote['ask'] or target<=0
                or not created<quote['event_us']<=now or not created<quote['received_us']<=now
                or now-quote['event_us']>5e6 or now-quote['received_us']>5e6):return None
        px=quote['bid'] if source['side']=='long' else quote['ask']
        if not (px>=target if source['side']=='long' else px<=target):return None
        row={'version':VERSION,'source_id':source['id'],'instrument':source['instrument'],'timeframe':source['timeframe'],
             'side':source['side'],'target':target,'observed_price':px,'observed_us':now,
             'quote_event_us':quote['event_us'],'quote_received_us':quote['received_us'],
             'quote_event_id':quote.get('input_event_id'),'status':'objective_before_entry','reason':MESSAGE,
             'paper_entry':False,'trade_outcome':None}
        row['id']=digest(row)
        with self.workspace.lock,self.workspace.db:
            self.workspace.db.execute('INSERT OR IGNORE INTO watch_objective_observations VALUES(?,?,?)',
                (source['id'],now,json.dumps(row,allow_nan=False)))
            self.workspace.db.execute('DELETE FROM watch_objective_observations WHERE source_id IN (SELECT source_id FROM watch_objective_observations ORDER BY observed_us DESC LIMIT -1 OFFSET 10000)')
        self.rows[source['id']]=row
        if len(self.rows)>10000:
            for i,_ in sorted(self.rows.items(),key=lambda p:p[1]['observed_us'])[:len(self.rows)-10000]:self.rows.pop(i,None)
        if self.notify:
            try:self.notify(self.current(source,now),now)
            except Exception:self.last_error='Objective observation saved; its optional watch notification could not be queued.'
        return row

    def current(self,source,now):
        if not source:return None
        row=self.get(source,now)
        return {**source,'watch_observation':row} if row else source


class ObservedAutonomous:
    """Observe only; no producer field, plan, transition or paper fill changes."""
    def __init__(self,producer,lifecycle):
        self.producer=producer;self.lifecycle=lifecycle

    def __getattr__(self,name):return getattr(self.producer,name)

    def on_quote(self,event,engine,product=None,clock_status=None,blocked=None):
        self.producer.on_quote(event,engine,product,clock_status,blocked)
        now=self.producer.clock();quote=quote_event(event,now)
        if not quote or blocked:return
        for source in list(self.producer.items.values()):
            if source.get('instrument')==event.instrument:
                try:self.lifecycle.observe(source,quote,now)
                except Exception:self.lifecycle.last_error='Watch objective observation unavailable; inspect the operational overlay.'
