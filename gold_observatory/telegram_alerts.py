"""Private, allowlisted Telegram delivery with a durable alert outbox.

The token is only read from an owner-private file. Network errors never include
the URL, token or response body. Ambiguous sends are not retried automatically.
"""
import asyncio
import json
import os
import tempfile
import hashlib
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from .models import now_us
from .telegram_messages import payload as telegram_payload


class TelegramError(Exception):
    def __init__(self, reason, retry_after=0, uncertain=False):
        super().__init__(reason)
        self.retry_after=retry_after
        self.uncertain=uncertain


class TelegramAPI:
    def __init__(self, token):self.token=token

    def call(self, method, body=None):
        if method not in {'getMe','getWebhookInfo','getUpdates','sendMessage','editMessageText'}:
            raise ValueError('Unsupported Telegram method')
        request=urllib.request.Request('https://api.telegram.org/bot'+self.token+'/'+method,
            data=json.dumps(body or {}).encode(),headers={'Content-Type':'application/json'},method='POST')
        try:
            with urllib.request.urlopen(request,timeout=12) as response:
                result=json.loads(response.read(1_000_000))
        except urllib.error.HTTPError as error:
            try:result=json.loads(error.read(10000))
            except Exception:result={'ok':False,'error_code':error.code}
        except Exception:
            raise TelegramError('Telegram network response uncertain',uncertain=True) from None
        if not result.get('ok'):
            code=result.get('error_code')
            if method=='editMessageText' and code==400 and 'message is not modified' in str(result.get('description','')).lower():
                return {'message_id':body.get('message_id'),'unchanged':True}
            if code==429:
                delay=min(3600,max(2,int(result.get('parameters',{}).get('retry_after',30))))
                raise TelegramError('Telegram rate limited',retry_after=delay)
            raise TelegramError({401:'Telegram token rejected',403:'Telegram chat blocked or unavailable',409:'Telegram updates have another consumer'}.get(code,'Telegram request rejected'),retry_after=30 if code and code>=500 else 0)
        return result['result']


def load_config(path):
    try:
        value=json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(value,dict):return {}
        return value
    except (OSError,ValueError):return {}


def save_config(path,config):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.telegram-',suffix='.tmp',dir=path.parent)
    temporary=Path(name)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            stream.write(json.dumps(config,indent=2));stream.flush();os.fsync(stream.fileno())
        temporary.chmod(0o600);temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def message(row):
    from .telegram_messages import plain_message
    return plain_message(row)


class TelegramAlerts:
    def __init__(self,store,config_path='.secrets/telegram.json',api_factory=TelegramAPI,clock=None,*,collector_only=False,cursor_prefix=''):
        from .telegram_settings import TelegramSettings
        # Market decisions use checked application UTC, which can differ from
        # the host clock. Comparing them to time.time() silently lost entries.
        self.store=store;self.path=Path(config_path);self.api_factory=api_factory;self.clock=clock or (lambda:now_us()/1e6)
        self.collector_only=collector_only;self.cursor_prefix=cursor_prefix
        if collector_only and not cursor_prefix:raise ValueError('A collector needs an independent cursor namespace')
        self.settings=TelegramSettings(self.path,api_factory,self.clock);self.accounts=None;self.signal_policy=None;self.signal_admit=None
        self.watch_policy=None
        self.watch_signal_current=None
        self.watch_economics=None
        self.last_error=None;self.last_poll=None;self.pair_retry_at=0
        store.db.executescript("""CREATE TABLE IF NOT EXISTS alert_deliveries(
            alert_id TEXT NOT NULL,chat_id TEXT NOT NULL,status TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,next_try REAL NOT NULL DEFAULT 0,
            updated REAL NOT NULL,message_id INTEGER,error TEXT,
            PRIMARY KEY(alert_id,chat_id));
            CREATE TABLE IF NOT EXISTS telegram_outbox(id TEXT PRIMARY KEY,owner TEXT NOT NULL,created_us INTEGER NOT NULL,bot_key TEXT NOT NULL,body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS telegram_cursors(name TEXT PRIMARY KEY,value INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS telegram_delivery_pending ON alert_deliveries(status,next_try,updated);""")
        if not collector_only:
            with store.db:
                store.db.execute("UPDATE alert_deliveries SET status='uncertain',error='Application stopped during send; check Telegram before retrying' WHERE status='sending'")
        # Independent setup history is never retrospectively broadcast on install.
        if self.table('autonomous_updates'):
            with store.db:store.db.execute('INSERT OR IGNORE INTO telegram_cursors VALUES(?,?)',(cursor_prefix+'autonomous_updates',self.maximum('autonomous_updates','seq')))

    def table(self,name):
        return bool(self.store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone())

    def maximum(self,table,column):
        return self.store.db.execute(f'SELECT COALESCE(MAX({column}),0) FROM {table}').fetchone()[0]

    def account_map(self):return self.accounts() if self.accounts else None

    def active(self,username):
        accounts=self.account_map()
        return accounts is None or bool(accounts.get(username,{}).get('enabled'))

    def owner_targets(self,c):
        accounts=self.account_map()
        if accounts is None:return [str(t) for t in c.get('owner_chat_ids',[])][:10]
        return list(dict.fromkeys(str(t) for u,a in accounts.items() if a.get('enabled') and a.get('role')=='owner' for t in c.get('user_chat_ids',{}).get(u,[])))[:10]

    def status(self,username=None):
        c=self.settings.read();targets=c.get('user_chat_ids',{}).get(username,[]) if username else self.owner_targets(c)
        return {'configured':bool(c.get('token')),'connected':bool(c.get('enabled') and targets),
            'recipients':len(targets),'last_poll':self.last_poll,'error':self.last_error,'browser_independent':True}

    def deliveries(self,ids):
        if not ids:return {}
        rows=self.store.db.execute('SELECT alert_id,status,attempts,updated,error FROM alert_deliveries WHERE alert_id IN ('+','.join('?' for _ in ids)+')',ids)
        result={}
        for identifier,status,attempts,updated,error in rows:
            result.setdefault(identifier,[]).append({'status':status,'attempts':attempts,'updated':updated,'error':error})
        return result

    def bot_key(self,c):return hashlib.sha256(c['token'].encode()).hexdigest()

    def targets(self,c,row):
        who=row.get('owner_username','owner')
        if not self.active(who):return []
        preference=self.settings.preferences(c,who)
        key={'setup':'setup_updates','signal':'entry_signals' if row.get('stage')=='candidate' else 'trade_updates','signal_watch':'developing_moves','news':'news_alerts','connection':None}.get(row.get('kind'),'price_alerts')
        if row.get('kind') in ('signal','signal_watch') and (not preference.get(key) or row['instrument'] not in preference['instruments'] or row['timeframe'] not in preference['timeframes'] or row['updated_us']<c.get('subscription_since_us',{}).get(who,0)):
            return []
        mine=c.get('user_chat_ids',{}).get(who,[]) if key is None or preference.get(key) else []
        # A universal macro reminder is sent once to each subscribed private
        # chat. Owner copies remain enabled for client-specific trade/watch alerts.
        if row.get('kind') in ('news','signal_watch'):return list(dict.fromkeys(str(t) for t in mine))[:10]
        return list(dict.fromkeys(self.owner_targets(c)+[str(t) for t in mine]))[:10]

    def enqueue(self,row,c):
        from .models import canonical
        self.store.db.execute('INSERT OR IGNORE INTO telegram_outbox VALUES(?,?,?,?,?)',(row['id'],row['owner_username'],row['updated_us'],self.bot_key(c),canonical(row)))
        for target in self.targets(c,row):
            self.store.db.execute("INSERT OR IGNORE INTO alert_deliveries(alert_id,chat_id,status,updated) VALUES(?,?,'queued',?)",(row['id'],target,self.clock()))

    def connection_test(self,username):
        from uuid import uuid4
        c=self.settings.read()
        if not c.get('token') or not c.get('enabled') or not c.get('user_chat_ids',{}).get(username):raise ValueError('Connect your Telegram chat first')
        row={'id':'test-'+str(uuid4()),'kind':'connection','owner_username':username,'updated_us':int(self.clock()*1e6)}
        recent=self.store.db.execute("SELECT 1 FROM telegram_outbox WHERE owner=? AND created_us>? AND json_extract(body,'$.kind')='connection' LIMIT 1",(username,row['updated_us']-30_000_000)).fetchone()
        if recent:raise ValueError('Wait 30 seconds before another connection test')
        with self.store.db:self.enqueue(row,c)
        return {'queued':True,'id':row['id']}

    def signal_rows(self,source,c,*,recovery=False):
        stage=source.get('stage');paper=source.get('paper') or {};g=source.get('geometry') or {}
        if not recovery:
            from .developing_alerts import rows
            watches=rows(self,source,c)
        else:watches=[]
        if stage=='candidate':
            if source.get('entry_deadline_us') and self.clock()*1e6>source['entry_deadline_us']:return []
            # The earlier candle-confirmation candidate has no eligible quote yet.
            if not (source.get('confirmed_us') and g.get('quote_event_us',0)>source['confirmed_us'] and g.get('risk',0)>0 and g.get('reward',0)>0 and g.get('scenario_net_rr') is not None and g.get('additional_cost') is not None):return watches
            category='entry_signals'
        elif stage in {'paper_active','stopped','target_reached','time_exit','suspended'} and paper:
            category='trade_updates'
        else:return watches
        age=self.clock()*1e6-source['updated_us']
        if age<0 or age>120_000_000 and not (recovery and paper and category=='trade_updates'):return []
        rows=list(watches)
        for who,chats in c.get('user_chat_ids',{}).items():
            pref=self.settings.preferences(c,who)
            if not chats or not self.active(who) or not pref.get(category) or source['instrument'] not in pref['instruments'] or source['timeframe'] not in pref['timeframes']:continue
            if source['updated_us']<c.get('subscription_since_us',{}).get(who,c['enabled_since_us']):continue
            account_policy=None
            if self.signal_policy and stage in ('candidate','paper_active') and not recovery:
                account_policy=(self.signal_admit or self.signal_policy)(who,source,int(self.clock()*1e6))
                if account_policy['status']=='blocked':continue
            from .models import digest
            row={k:source[k] for k in ('instrument','timeframe','stage','reason','updated_us','side','plan','geometry','family','horizon','confirmed_us','entry_deadline_us','tick_size','last_quote','last_evidence_id','evidence_id') if k in source}
            if account_policy and account_policy.get('decision_key'):row['signal_decision']=account_policy
            if account_policy and account_policy.get('mode')=='prop':row['account_policy']=account_policy
            if paper:row['paper']={k:paper[k] for k in ('entry','entry_us','entry_quote','exit','exit_us','net_r') if k in paper}
            if recovery:
                original=datetime.fromtimestamp(source['updated_us']/1e6,timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')
                row.update(stage='delayed_paper_status',original_stage=stage,original_updated_us=source['updated_us'],
                    reason=f"DELAYED DELIVERY — NOT A NEW ENTRY. Recorded {stage.replace('_',' ')} at {original}. {source['reason']}")
            rows.append({**row,'id':digest(['telegram-signal',source['id'],stage,who,self.bot_key(c)]),'source_id':source['id'],'kind':'signal','owner_username':who})
        return rows

    def recover_paper_status(self,c,since):
        """Latest recorded states only; never resurrect an old entry candidate."""
        rows=self.store.db.execute('SELECT a.body FROM autonomous_updates a JOIN (SELECT id,MAX(seq) seq FROM autonomous_updates WHERE updated_us>=? GROUP BY id) b ON a.seq=b.seq WHERE json_extract(a.body,\'$.paper\') IS NOT NULL LIMIT 100',(since,)).fetchall()
        queued=[]
        with self.store.db:
            for raw, in rows:
                for row in self.signal_rows(json.loads(raw),c,recovery=True):
                    self.enqueue(row,c);queued.append(row['id'])
        return queued

    def collect(self,c):
        # Persistent cursors plus the outbox bound work per tick and survive restart.
        with self.store.db:
            sources=[('autonomous_updates','seq')] if self.collector_only else [('chart_alerts','seq'),('setup_notifications','rowid'),('autonomous_updates','seq')]
            for table,column in sources:
                if not self.table(table):continue
                name=self.cursor_prefix+table
                prior=self.store.db.execute('SELECT value FROM telegram_cursors WHERE name=?',(name,)).fetchone()
                if prior is None and table=='autonomous_updates':
                    self.store.db.execute('INSERT INTO telegram_cursors VALUES(?,?)',(name,self.maximum(table,column)));continue
                cursor=prior[0] if prior else 0
                for seq,raw in self.store.db.execute(f'SELECT {column},body FROM {table} WHERE {column}>? ORDER BY {column} LIMIT 100',(cursor,)).fetchall():
                    row=json.loads(raw)
                    # Do not consume a not-yet-due row. A clock adjustment must
                    # defer notification, not permanently advance past it.
                    if table=='autonomous_updates' and row.get('updated_us',0)>self.clock()*1e6:break
                    cursor=seq
                    if row.get('updated_us',0)<c.get('enabled_since_us',int(self.clock()*1e6)):continue
                    if table=='autonomous_updates':
                        for signal in self.signal_rows(row,c):self.enqueue(signal,c)
                    elif table!='chart_alerts' or row.get('status')=='triggered':
                        row.setdefault('owner_username','owner');self.enqueue(row,c)
                self.store.db.execute('INSERT OR REPLACE INTO telegram_cursors VALUES(?,?)',(name,cursor))
        if not self.collector_only:
            from .market_notifications import collect
            collect(self,c)

    async def tick(self):
        config=self.settings.read();self.last_poll=self.clock()
        if not config.get('enabled') or not config.get('token'):return
        self.collect(config)
        if self.collector_only:return # The running application remains the sole sender.
        pending=self.store.db.execute("SELECT d.alert_id,d.chat_id,d.attempts,o.bot_key,o.body FROM alert_deliveries d JOIN telegram_outbox o ON o.id=d.alert_id WHERE d.status IN ('queued','retry') AND d.next_try<=? ORDER BY d.updated LIMIT 10",(self.clock(),)).fetchall()
        for identifier,target,attempts,bot_key,raw in pending:
            config=self.settings.read();row=json.loads(raw)
            if not config.get('enabled') or not config.get('token'):break
            if row.get('kind')=='signal_watch':
                from .developing_alerts import deliverable
                current=self.watch_signal_current(row.get('source_id')) if self.watch_signal_current else None
                if not deliverable(row,current,int(self.clock()*1e6)):
                    with self.store.db:self.store.db.execute("UPDATE alert_deliveries SET status='cancelled',error='Developing watch expired or changed stage',updated=? WHERE alert_id=? AND chat_id=?",(self.clock(),identifier,target))
                    continue
            if row.get('kind')=='news':
                from .market_notifications import deliverable
                if not deliverable(row,int(self.clock()*1e6)):
                    with self.store.db:self.store.db.execute("UPDATE alert_deliveries SET status='cancelled',error='News reminder expired, changed schedule or phase ended',updated=? WHERE alert_id=? AND chat_id=?",(self.clock(),identifier,target))
                    continue
            if row.get('kind')=='signal' and row.get('stage')=='candidate' and self.clock()*1e6-row['updated_us']>120_000_000:
                with self.store.db:self.store.db.execute("UPDATE alert_deliveries SET status='cancelled',error='Entry candidate expired before delivery' WHERE alert_id=? AND chat_id=?",(identifier,target))
                continue
            if row.get('kind')=='signal' and row.get('stage')=='candidate':
                checked=self.clock()*1e6;quote=(row.get('geometry') or {}).get('quote_received_us')
                expired=row.get('entry_deadline_us') and checked>row['entry_deadline_us']
                stale=quote is not None and not 0<=checked-quote<=5_000_000
                if expired or stale:
                    with self.store.db:self.store.db.execute("UPDATE alert_deliveries SET status='cancelled',error='Entry window expired or assessed quote became stale',updated=? WHERE alert_id=? AND chat_id=?",(self.clock(),identifier,target))
                    continue
            if bot_key!=self.bot_key(config) or target not in self.targets(config,row):
                with self.store.db:self.store.db.execute("UPDATE alert_deliveries SET status='cancelled',error='Recipient disconnected or bot changed' WHERE alert_id=? AND chat_id=?",(identifier,target))
                continue
            if row.get('kind')=='signal' and row.get('stage')=='paper_active':
                # A queued paper entry ages into a status report, never a fresh
                # trading instruction. Keep its original entry and timestamps.
                checked=int(self.clock()*1e6);g=row.get('geometry') or {}
                times=[g.get('quote_event_us'),g.get('quote_received_us'),(row.get('paper') or {}).get('entry_us')]
                if any(not isinstance(t,(int,float)) or not 0<=checked-t<=5_000_000 for t in times):
                    row.update(stage='delayed_paper_status',original_stage='paper_active',original_updated_us=row['updated_us'])
            if self.watch_policy and row.get('kind')=='setup':
                row['signal_decision']=self.watch_policy(row.get('owner_username','owner'),row,int(self.clock()*1e6),record=True)
            if self.signal_policy and row.get('kind')=='signal' and row.get('stage') in ('candidate','paper_active'):
                policy=self.signal_policy(row.get('owner_username','owner'),row,int(self.clock()*1e6))
                if policy['status']=='blocked':
                    with self.store.db:self.store.db.execute("UPDATE alert_deliveries SET status='cancelled',error='Account signal policy blocks this entry',updated=? WHERE alert_id=? AND chat_id=?",(self.clock(),identifier,target))
                    continue
                if policy.get('mode')=='prop':row['account_policy']=policy
                if policy.get('decision_key'):row['signal_decision']=policy
            with self.store.db:self.store.db.execute("UPDATE alert_deliveries SET status='sending',attempts=attempts+1,updated=? WHERE alert_id=? AND chat_id=?",(self.clock(),identifier,target))
            try:
                row={**row,'delivery_started_us':int(self.clock()*1e6)}
                answer=await asyncio.to_thread(self.api_factory(config['token']).call,'sendMessage',{'chat_id':target,**telegram_payload(row),'disable_notification':False})
                with self.store.db:self.store.db.execute("UPDATE alert_deliveries SET status='delivered',message_id=?,error=NULL,updated=? WHERE alert_id=? AND chat_id=?",(answer['message_id'],self.clock(),identifier,target))
                self.last_error=None
            except TelegramError as error:
                status='uncertain' if error.uncertain else 'retry' if error.retry_after and attempts<4 else 'failed'
                self.last_error=str(error)
                with self.store.db:self.store.db.execute('UPDATE alert_deliveries SET status=?,error=?,next_try=?,updated=? WHERE alert_id=? AND chat_id=?',(status,str(error),self.clock()+error.retry_after,self.clock(),identifier,target))
            await asyncio.sleep(.1)

    async def pairing_poll(self):
        try:
            await asyncio.to_thread(self.settings.poll_pairings,self.account_map())
            self.pair_retry_at=self.clock()+15
        except TelegramError as error:
            self.last_error=str(error);self.pair_retry_at=self.clock()+max(15,error.retry_after)
        except Exception:
            self.last_error='Telegram pairing poll unavailable; signal delivery continues.'
            self.pair_retry_at=self.clock()+15

    async def run(self):
        pairing=None
        try:
            while True:
                try:
                    # Entry delivery must not wait for an unrelated getUpdates
                    # request. Only one pairing task can be in flight.
                    await self.tick()
                    if self.clock()>=self.pair_retry_at and (pairing is None or pairing.done()):
                        pairing=asyncio.create_task(self.pairing_poll())
                except asyncio.CancelledError:raise
                except TelegramError as error:self.last_error=str(error)
                except Exception:self.last_error='Telegram delivery worker unavailable; inspect delivery status'
                await asyncio.sleep(.5)
        finally:
            if pairing and not pairing.done():pairing.cancel()
            if pairing:await asyncio.gather(pairing,return_exceptions=True)
