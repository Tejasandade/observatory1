"""Owner-side bot pairing. Never prints a token, message contents or chat IDs."""
import json
import secrets
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gold_observatory.telegram_alerts import TelegramAPI,TelegramError,load_config,save_config

PATH=ROOT/'.secrets/telegram.json'
def main():
    config=load_config(PATH)
    if not config.get('token'):raise ValueError('Private Telegram token has not been configured')
    api=TelegramAPI(config['token'])
    bot=api.call('getMe')
    if bot.get('username','').lower()!='observatory_alert_bot':raise ValueError('Unexpected bot identity')
    mode=sys.argv[1] if len(sys.argv)>1 else 'probe'
    if mode=='pair':
        if api.call('getWebhookInfo').get('url'):raise ValueError('Bot already has a webhook; pairing was not changed')
        code=secrets.token_urlsafe(24)
        config['pairing']={'code':code,'expires':time.time()+3600,'username':'owner'}
        config.setdefault('created_us',int(time.time()*1e6));save_config(PATH,config)
        print(json.dumps({'bot':bot['username'],'pair_link':'https://t.me/'+bot['username']+'?start='+code}))
    elif mode=='poll':
        pairing=config.get('pairing',{})
        if pairing.get('expires',0)<time.time():raise ValueError('Pairing link expired; create a new one')
        updates=api.call('getUpdates',{'offset':config.get('offset',0),'timeout':0,'allowed_updates':['message']})
        matched=None
        for update in updates:
            config['offset']=max(config.get('offset',0),update['update_id']+1)
            msg=update.get('message',{});chat=msg.get('chat',{})
            if chat.get('type')=='private' and msg.get('text')=='/start '+pairing.get('code',''):
                matched=str(chat['id']);break
        if matched:
            config['owner_chat_ids']=[matched];config.setdefault('user_chat_ids',{})['owner']=[matched]
            config['enabled']=True;config['enabled_since_us']=int(time.time()*1e6)
            config.pop('pairing',None);save_config(PATH,config)
            answer=api.call('sendMessage',{'chat_id':matched,'text':'Observatory Telegram alerts connected. Your alerts go only to your approved chat. Client alerts can also reach you; their own chat will be configured separately. This is a connection test, not a trading signal.','disable_notification':False})
            print(json.dumps({'paired':True,'connection_message_delivered':bool(answer.get('message_id'))}))
        else:
            save_config(PATH,config);print(json.dumps({'paired':False,'waiting_for_private_start_link':True}))
    else:print(json.dumps({'bot_verified':True,'username':bot['username'],'enabled':bool(config.get('enabled'))}))

if __name__=='__main__':
    try:main()
    except (TelegramError,ValueError) as error:print(json.dumps({'error':str(error)}));sys.exit(1)
    except Exception:print(json.dumps({'error':'Telegram setup failed; private values withheld'}));sys.exit(1)
