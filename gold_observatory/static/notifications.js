"use strict";
(()=>{
 const $=id=>document.getElementById(id);let identity,pairPending=false,testId=null,busy=false;
 const flags=['price_alerts','setup_updates','entry_signals','trade_updates','news_alerts','developing_moves'];
 async function api(path,method='GET',body){const r=await fetch('/api/telegram/'+path,{method,headers:{'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});const value=await r.json();if(!r.ok)throw Error(typeof value.detail==='string'?value.detail:'Request could not be accepted');return value;}
 function options(node,values,name,selected){node.replaceChildren();for(const value of values){const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.name=name;input.value=value;input.checked=selected.includes(value);label.append(input,document.createTextNode(value));node.append(label);}}
 async function refresh(initial=false){
  const u=await api('me');identity=u;$('bot-section').hidden=u.role!=='owner';
  $('pair-state').textContent=(u.bot_username?'@'+u.bot_username+' · ':'')+u.username+' · '+(u.paired?'Connected to your private chat.':'Chat not connected.');
  $('pair-button').disabled=!u.configured;$('test-button').disabled=!u.paired;$('unlink-button').disabled=!u.paired;
  if(u.paired&&pairPending){pairPending=false;$('pair-link').hidden=true;status('Telegram connected. Send a connection test to verify delivery.');}
  if(initial){for(const flag of flags)$('preferences-form').elements[flag].checked=u.preferences[flag];options($('market-options'),u.instruments,'instruments',u.preferences.instruments);options($('frame-options'),u.timeframes,'timeframes',u.preferences.timeframes);status(u.configured?'Bot ready. Connect each account’s private chat.':'The owner needs to configure the bot first.');}
  if(u.role==='owner'){const data=await api('admin'),table=document.createElement('table');for(const a of data.accounts){const tr=document.createElement('tr');for(const value of [a.username,a.role,a.enabled?'Enabled':'Disabled',a.paired?'Paired':'Not paired']){const td=document.createElement('td');td.textContent=value;tr.append(td);}table.append(tr);}$('paired-accounts').replaceChildren(table);}
  if(testId){const d=await api('delivery/'+encodeURIComponent(testId));$('test-status').textContent='Connection test: '+(d.deliveries.map(x=>x.status).join(' · ')||'queued');if(d.deliveries.length&&d.deliveries.every(x=>!['queued','retry','sending'].includes(x.status)))testId=null;}
 }
 function status(text){$('telegram-status').textContent=text;}
 async function action(fn){if(busy)return;busy=true;try{await fn();}catch(e){status(e.message);}finally{busy=false;}}
 $('bot-form').addEventListener('submit',e=>{e.preventDefault();action(async()=>{const input=$('bot-token'),token=input.value.trim();input.value='';status('Verifying bot privately…');try{const r=await api('admin/configure','POST',{token});status('@'+r.bot_username+' verified. Connect each account below.');pairPending=false;$('pair-link').hidden=true;await refresh();}finally{input.value='';}});});
 $('pair-button').onclick=()=>action(async()=>{const r=await api('pair','POST');const url=new URL(r.url);if(url.protocol!=='https:'||url.hostname!=='t.me')throw Error('Invalid pairing link');$('pair-link').href=url.href;$('pair-link').hidden=false;pairPending=true;status('Open the private Telegram link and press Start. Waiting for pairing…');});
 $('test-button').onclick=()=>action(async()=>{const r=await api('test','POST');testId=r.id;$('test-status').textContent='Connection test queued…';});
 $('unlink-button').onclick=()=>action(async()=>{await api('unlink','POST');pairPending=false;$('pair-link').hidden=true;await refresh();status('Your chat has been disconnected.');});
 $('preferences-form').onsubmit=e=>{e.preventDefault();action(async()=>{const form=e.currentTarget,data={};for(const flag of flags)data[flag]=form.elements[flag].checked;for(const key of ['instruments','timeframes'])data[key]=Array.from(form.querySelectorAll('input[name="'+key+'"]:checked'),x=>x.value);await api('preferences','PUT',data);status('Preferences saved. New subscriptions begin now.');});};
 action(()=>refresh(true));setInterval(()=>{if(!document.hidden&&!busy&&(pairPending||testId))action(()=>refresh());},3000);
})();
