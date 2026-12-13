"""Private bot configuration, single-use account pairing and opt-in subscriptions."""
import hashlib
import secrets
import threading
import time
from pathlib import Path

from .telegram_alerts import TelegramAPI, TelegramError, load_config, save_config

DEFAULTS={'price_alerts':True,'setup_updates':True,'entry_signals':True,'trade_updates':True,
          'news_alerts':True,
          'developing_moves':False,
          'instruments':['delta:PAXGUSD','delta:BTCUSD'],'timeframes':['1m','5m','15m','1h','4h','1d']}


class TelegramSettings:
    def __init__(self,path,api_factory=TelegramAPI,clock=time.time):
        self.path=Path(path);self.api_factory=api_factory;self.clock=clock;self.lock=threading.RLock()

    def read(self):
        with self.lock:return load_config(self.path)

    def update(self,fn):
        with self.lock:
            c=load_config(self.path);result=fn(c);save_config(self.path,c);return result

    def configure(self,token):
        # All network failures are sanitized by TelegramAPI; never return the token.
        api=self.api_factory(token);bot=api.call('getMe')
        if not bot.get('is_bot') or not bot.get('username'):raise ValueError('Token must identify a Telegram bot')
        if api.call('getWebhookInfo').get('url'):raise ValueError('This bot has a webhook. Use a dedicated alert bot; its webhook was not changed.')
        def apply(c):
            changed=c.get('token')!=token
            if changed:c.clear() # Another bot cannot inherit chat identities or update offsets.
            c.update(token=token,bot_username=bot['username'],enabled=True)
            c.setdefault('enabled_since_us',int(self.clock()*1e6))
            return {'configured':True,'bot_username':bot['username'],'pairing_required':changed}
        return self.update(apply)

    def preferences(self,c,username):
        return {**DEFAULTS,**c.get('preferences',{}).get(username,{})}

    def status(self,username):
        c=self.read();mine=c.get('user_chat_ids',{}).get(username,[])
        return {'configured':bool(c.get('token')),'enabled':bool(c.get('enabled')),
                'bot_username':c.get('bot_username'),'paired':bool(mine),
                'preferences':self.preferences(c,username),'owner_copy_enabled':True}

    def pair(self,username,role):
        code=secrets.token_urlsafe(24)
        def apply(c):
            if not c.get('token') or not c.get('bot_username'):raise ValueError('The owner must configure the bot first')
            c['pairings']={u:p for u,p in c.get('pairings',{}).items() if p['expires']>=self.clock()}
            c.setdefault('pairings',{})[username]={'hash':hashlib.sha256(code.encode()).hexdigest(),'expires':self.clock()+900,'role':role}
            return {'url':'https://t.me/'+c['bot_username']+'?start='+code,'expires_in_seconds':900}
        return self.update(apply)

    def preferences_update(self,username,preferences):
        def apply(c):
            old=self.preferences(c,username)
            c.setdefault('preferences',{})[username]=preferences
            # A change starts a new subscription baseline, never an alert backlog.
            if old!=preferences:c.setdefault('subscription_since_us',{})[username]=int(self.clock()*1e6)
            return {'saved':True}
        return self.update(apply)

    def unlink(self,username):
        def apply(c):
            mine=c.setdefault('user_chat_ids',{}).pop(username,[])
            c['owner_chat_ids']=[x for x in c.get('owner_chat_ids',[]) if str(x) not in {str(v) for v in mine}]
            c.setdefault('pairings',{}).pop(username,None)
            return {'unlinked':True}
        return self.update(apply)

    def poll_pairings(self,accounts=None):
        snapshot=self.read()
        if not snapshot.get('token') or not snapshot.get('pairings'):return []
        updates=self.api_factory(snapshot['token']).call('getUpdates',{'offset':snapshot.get('pair_offset',0),'timeout':0,'limit':50,'allowed_updates':['message']})
        def apply(c):
            if c.get('token')!=snapshot['token']:return []
            pairs=c.setdefault('pairings',{});now=self.clock();linked=[]
            for update in updates:
                c['pair_offset']=max(c.get('pair_offset',0),int(update['update_id'])+1)
                m=update.get('message',{});chat=m.get('chat',{});text=m.get('text','')
                if chat.get('type')!='private' or not text.startswith('/start '):continue
                digest=hashlib.sha256(text[7:].strip().encode()).hexdigest()
                for username,pair in list(pairs.items()):
                    if pair['expires']<now or not secrets.compare_digest(pair['hash'],digest):continue
                    account=(accounts or {}).get(username)
                    if accounts is not None and (not account or not account.get('enabled')):continue
                    target=str(chat['id'])
                    # Each private chat belongs to one application account.
                    if any(target in [str(v) for v in ids] for user,ids in c.get('user_chat_ids',{}).items() if user!=username):continue
                    c.setdefault('user_chat_ids',{})[username]=[target]
                    role=account['role'] if account else pair['role']
                    if role=='owner':c['owner_chat_ids']=list(dict.fromkeys([*c.get('owner_chat_ids',[]),target]))
                    c.setdefault('preferences',{}).setdefault(username,dict(DEFAULTS))
                    c.setdefault('subscription_since_us',{})[username]=int(now*1e6)
                    pairs.pop(username,None);linked.append(username);break
            c['pairings']={u:p for u,p in pairs.items() if p['expires']>=now}
            return linked
        return self.update(apply)
