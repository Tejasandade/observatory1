"""Opt-in setup state notifications, routed by subscriber account.

Subscriptions begin at the current state. Restart/offline history never emits
retrospective notifications. Only changed, meaningful states are queued.
"""
import json
from uuid import uuid4
from typing import Literal
from pydantic import Field
from .models import StrictModel,canonical,digest,now_us
from .chart_alerts import observed_quote


class SetupWatchInput(StrictModel):
    source:Literal['thesis','independent']
    source_id:str=Field(min_length=1,max_length=64)
    approach_distance:float=Field(default=0,ge=0,le=100000)


STAGES={'watching','testing','reclaimed','confirmed','entry_candidate','candidate','paper_active','setup_developing','confirmation_pending','costs_missing',
        'invalidated','expired','target_reached','stopped','time_exit','suspended','cancelled',
        'feed_blocked','quote_blocked','risk_blocked','spread_blocked','rr_blocked','do_not_chase'}


class SetupAlerts:
    def __init__(self,store):
        self.store=store
        store.db.executescript('''CREATE TABLE IF NOT EXISTS setup_watches(
            id TEXT PRIMARY KEY,owner TEXT NOT NULL,body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS setup_notifications(
            id TEXT PRIMARY KEY,owner TEXT NOT NULL,updated_us INTEGER NOT NULL,body TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS setup_notification_time ON setup_notifications(updated_us);''')
        self.items={x['id']:x for x in self.rows()};self.started=set()
        self.decision_source=None

    def rows(self,owner=None):
        rows=[json.loads(r[0]) for r in self.store.db.execute('SELECT body FROM setup_watches')]
        return [x for x in rows if owner is None or x['owner_username']==owner]

    def save(self,row):
        with self.store.db:self.store.db.execute('INSERT OR REPLACE INTO setup_watches VALUES(?,?,?)',(row['id'],row['owner_username'],canonical(row)))

    def create(self,data,owner,current):
        existing=next((x for x in self.items.values() if (x['owner_username'],x['source'],x['source_id'])==(owner,data['source'],data['source_id'])),None)
        if existing:return existing
        if sum(x['owner_username']==owner for x in self.items.values())>=50:raise ValueError('Maximum 50 setup watches per account')
        row={**data,'id':str(uuid4()),'owner_username':owner,'stage':current['stage'],'approaching':False,'created_us':now_us(),
             'instrument':current['instrument'],'timeframe':current.get('timeframe'),'label':current.get('thesis_label') or current.get('family') or current.get('label') or 'Setup'}
        self.save(row);self.items[row['id']]=row;self.started.add(row['id']);return row

    def delete(self,identifier,owner):
        row=self.items.get(identifier)
        if not row or row['owner_username']!=owner:return False
        with self.store.db:self.store.db.execute('DELETE FROM setup_watches WHERE id=?',(identifier,))
        self.items.pop(identifier);self.started.discard(identifier);return True

    def source(self,row,entry,autonomous):
        if row['source']=='thesis':
            t=entry.items.get(row['source_id']);s=entry.states.get(row['source_id'])
            return ({**s,'label':t['label'],'lower':t['lower'],'upper':t['upper'],'timeframe':t['timeframe']} if t and s else None)
        s=autonomous.items.get(row['source_id'])
        if s is None:
            # The independent clock removes finished setups from the live list.
            # Keep their last journalled state available for exit/expiry alerts.
            stored=self.store.db.execute('SELECT body FROM autonomous_updates WHERE id=? ORDER BY seq DESC LIMIT 1',(row['source_id'],)).fetchone()
            if stored:s=json.loads(stored[0])
        return {**s,'label':s['family']} if s else None

    def observe(self,entry,autonomous,engine,now=None):
        now=now or now_us()
        for row in list(self.items.values()):
            source=self.source(row,entry,autonomous)
            if not source:continue
            stage=source['stage'];approaching=False
            if row['approach_distance'] and row['source']=='thesis' and stage not in ('invalidated','expired','target_reached'):
                event=engine.latest.get((source['instrument'],'book')) or engine.latest.get((source['instrument'],'quote'))
                q=observed_quote(event) if event else None
                if q and not event.historical and 0<=now-event.event_us<=15e6 and 0<=now-event.received_us<=15e6:
                    price=(q.bid+q.ask)/2
                    distance=max(source['lower']-price,price-source['upper'],0)
                    approaching=0<distance<=row['approach_distance']
            initialized=row['id'] in self.started
            if initialized and ((stage!=row['stage'] and stage in STAGES) or (approaching and not row['approaching'])):
                notification={'id':digest([row['id'],stage,now]),'kind':'setup','owner_username':row['owner_username'],
                    'instrument':source['instrument'],'timeframe':source['timeframe'],'label':source['label'],
                    'stage':stage if stage!=row['stage'] else 'approaching_zone','reason':source['reason'] if stage!=row['stage'] else 'Fresh quote is approaching your watched zone.',
                    'updated_us':now,'source':row['source'],'source_id':row['source_id']}
                if source.get('plan'):
                    notification['plan']={k:source['plan'][k] for k in ('entry','stop','target','estimated_net_rr','entry_low','entry_high') if k in source['plan']}
                if source.get('geometry'):
                    notification['geometry']={k:source['geometry'][k] for k in ('entry','scenario_net_rr') if k in source['geometry']}
                if self.decision_source:
                    notification['entry_assessment']=self.decision_source(row['source'],row['source_id'],source)
                with self.store.db:self.store.db.execute('INSERT OR IGNORE INTO setup_notifications VALUES(?,?,?,?)',(notification['id'],row['owner_username'],now,canonical(notification)))
            if (stage,approaching)!=(row['stage'],row['approaching']):
                row.update(stage=stage,approaching=approaching);self.save(row)
            self.started.add(row['id'])

    def notifications(self,owner=None,since=0):
        query='SELECT body FROM setup_notifications WHERE updated_us>?';args=[since]
        if owner is not None:query+=' AND owner=?';args.append(owner)
        return [json.loads(r[0]) for r in self.store.db.execute(query+' ORDER BY updated_us DESC LIMIT 100',args)]
