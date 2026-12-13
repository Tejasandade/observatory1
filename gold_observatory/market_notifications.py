"""Idempotent, expiring macro reminders through the existing private outbox."""
from .models import digest
from .event_awareness import awareness,calendar_view
from .market_news import view as news_view


def notices(now):
    return awareness(now,calendar_view(now=now),news_view(now=now))['notices']


def deliverable(row,now,current=None):
    if now>=row.get('news_valid_until_us',0):return False
    for item in notices(now) if current is None else current:
        if item['event_id']!=row.get('news_event_id') or item['phase']!=row.get('news_phase'):continue
        if item['phase']=='scheduled_now' and now-item['at_us']>120_000_000:return False
        if item['phase']=='published' and now-item['observed_us']>120_000_000:return False
        return True
    return False


def collect(worker,config,current=None):
    if worker.collector_only:return
    now=int(worker.clock()*1e6);db=worker.store.db
    with db:
        db.execute("INSERT OR IGNORE INTO telegram_cursors VALUES('macro_alerts_started_us',?)",(now,))
        started=db.execute("SELECT value FROM telegram_cursors WHERE name='macro_alerts_started_us'").fetchone()[0]
        added=0
        for item in notices(now) if current is None else current:
            if item['phase']=='published' and (item['observed_us']<started or now-item['observed_us']>120_000_000):continue
            if item['phase']=='scheduled_now' and (item['at_us']<started or now-item['at_us']>120_000_000):continue
            for who,chats in config.get('user_chat_ids',{}).items():
                if not chats or not worker.active(who) or not worker.settings.preferences(config,who).get('news_alerts'):continue
                subscribed=config.get('subscription_since_us',{}).get(who,config.get('enabled_since_us',now))
                if item['phase']=='published' and item['observed_us']<subscribed:continue
                identifier=digest(['macro-reminder-v1',item['event_id'],item['phase'],who,worker.bot_key(config)])
                if db.execute('SELECT 1 FROM telegram_outbox WHERE id=?',(identifier,)).fetchone():continue
                deadline=min(item['valid_until_us'],item['at_us']+120_000_000) if item['phase']=='scheduled_now' else item['valid_until_us']
                row=dict(id=identifier,kind='news',owner_username=who,updated_us=now,
                    news_event_id=item['event_id'],news_phase=item['phase'],news_valid_until_us=deadline,
                    title=item['title'],scheduled_us=item['at_us'],observed_us=item.get('observed_us'),source_url=item['source_url'])
                worker.enqueue(row,config);added+=1
                if added>=80:return
