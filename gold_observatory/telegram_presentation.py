"""Idempotent presentation updates during a live application's next-reload window.

This edits only our already-delivered bot messages. It never creates an alert or
sends a duplicate notification. New application workers format at send time.
"""
import json
from .telegram_alerts import TelegramError
from .telegram_messages import FORMAT_VERSION,payload


class TelegramPresentation:
    def __init__(self,worker):
        self.worker=worker;self.db=worker.store.db
        self.db.execute('''CREATE TABLE IF NOT EXISTS telegram_message_formats(
            alert_id TEXT NOT NULL,chat_id TEXT NOT NULL,version INTEGER NOT NULL,
            status TEXT NOT NULL,next_try REAL NOT NULL DEFAULT 0,updated REAL NOT NULL,error TEXT,
            PRIMARY KEY(alert_id,chat_id,version))''')
        self.db.commit()

    def tick(self,config):
        w=self.worker;now=w.clock()
        if not config.get('enabled') or not config.get('token'):return {'status':'disabled'}
        row=self.db.execute('''SELECT d.alert_id,d.chat_id,d.message_id,o.bot_key,o.body
            FROM alert_deliveries d JOIN telegram_outbox o ON o.id=d.alert_id
            LEFT JOIN telegram_message_formats f ON f.alert_id=d.alert_id AND f.chat_id=d.chat_id AND f.version=?
            WHERE d.status='delivered' AND d.message_id IS NOT NULL AND d.updated>=?
            AND json_extract(o.body,'$.kind') IN ('signal','setup')
            AND (f.status IS NULL OR f.status IN ('retry','editing') AND f.next_try<=?)
            ORDER BY d.updated LIMIT 1''',(FORMAT_VERSION,now-86400,now)).fetchone()
        if not row:return {'status':'idle'}
        identifier,target,message_id,bot_key,raw=row;event=json.loads(raw)
        valid=bot_key==w.bot_key(config) and target in w.targets(config,event)
        with self.db:
            self.db.execute('''INSERT INTO telegram_message_formats VALUES(?,?,?, ?,?,?,NULL)
                ON CONFLICT(alert_id,chat_id,version) DO UPDATE SET status=excluded.status,next_try=excluded.next_try,updated=excluded.updated,error=NULL''',
                (identifier,target,FORMAT_VERSION,'editing' if valid else 'cancelled',now+30,now))
        if not valid:return {'status':'cancelled'}
        try:
            w.api_factory(config['token']).call('editMessageText',{'chat_id':target,'message_id':message_id,**payload(event)})
            status,error,delay='formatted',None,0
        except TelegramError as failure:
            status='retry' if failure.uncertain or failure.retry_after else 'failed'
            error=str(failure);delay=max(10,failure.retry_after)
        with self.db:
            self.db.execute('UPDATE telegram_message_formats SET status=?,next_try=?,updated=?,error=? WHERE alert_id=? AND chat_id=? AND version=?',
                (status,now+delay,now,error,identifier,target,FORMAT_VERSION))
        return {'status':status,'error':error}
