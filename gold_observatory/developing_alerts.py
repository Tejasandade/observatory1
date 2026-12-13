"""Optional, stage-deduplicated independent watches. Never an entry admission."""
from .autonomous import TERMINAL
from .entry_readiness import next_condition
from .models import digest


def phase(source):
    if not source or source.get('paper'):return None
    if source.get('watch_observation'):return 'ended'
    if source.get('stage') in TERMINAL:return 'ended'
    if source.get('confirmed_us'):return 'confirmed'
    if source.get('phase')=='awaiting_followthrough':return 'confirmation'
    if source.get('phase')=='awaiting_retest':return 'developing'
    return None


def rows(worker,source,config):
    if worker.collector_only:return []
    step=phase(source);now=int(worker.clock()*1e6)
    if not step or not 0<=now-source.get('updated_us',0)<120e6:return []
    if step!='ended' and worker.watch_economics and worker.watch_economics(source,now).get('status') in ('infeasible','blocked'):return []
    result=[]
    for user,chats in config.get('user_chat_ids',{}).items():
        p=worker.settings.preferences(config,user)
        if (not chats or not worker.active(user) or not p.get('developing_moves')
                or source['instrument'] not in p['instruments'] or source['timeframe'] not in p['timeframes']
                or source['updated_us']<config.get('subscription_since_us',{}).get(user,config.get('enabled_since_us',now))):continue
        if step=='ended':
            prior=[digest(['developing-watch-v1',source['id'],s,user,worker.bot_key(config)]) for s in ('developing','confirmation','confirmed')]
            if not worker.store.db.execute("SELECT 1 FROM alert_deliveries WHERE alert_id IN (?,?,?) AND status='delivered' LIMIT 1",prior).fetchone():continue
        result.append({'id':digest(['developing-watch-v1',source['id'],step,user,worker.bot_key(config)]),
            'kind':'signal_watch','source_id':source['id'],'owner_username':user,'watch_phase':step,
            'instrument':source['instrument'],'timeframe':source['timeframe'],'side':source['side'],
            'updated_us':source['updated_us'],'watch_valid_until_us':int(source['updated_us']+120e6),
            'origin_end_us':source.get('origin_end_us'),
            'condition':next_condition(source),'reason':(source.get('watch_observation') or {}).get('reason',source.get('reason','')),'stage':source['stage'],'plan':source.get('plan') or {}})
    return result


def deliverable(row,current,now):
    if row.get('watch_phase')=='ended':
        return bool(now<row.get('watch_valid_until_us',0) and (not current or phase(current)=='ended'))
    return bool(current and now<row.get('watch_valid_until_us',0)
        and current.get('id')==row.get('source_id') and phase(current)==row.get('watch_phase')
        and current.get('instrument')==row.get('instrument') and current.get('timeframe')==row.get('timeframe')
        and (not current.get('entry_deadline_us') or now<current['entry_deadline_us']))
