"use strict";
(()=>{
 const $=id=>document.getElementById(id),launches=document.createElement('div');launches.className='market-context-launches';
 launches.innerHTML='<button type="button" id="market-news-launch" aria-live="polite">◷ News</button><button type="button" id="market-session-launch" class="session-launch">Sessions</button>';$('chart-layout').append(launches);
 const dialog=document.createElement('dialog');dialog.className='market-context-dialog';dialog.id='market-context-dialog';dialog.setAttribute('aria-labelledby','market-context-title');
 dialog.innerHTML='<div class="context-heading"><div><small>MARKET CONTEXT</small><h2 id="market-context-title">News &amp; sessions</h2></div><button id="market-context-close" aria-label="Close news and sessions">×</button></div><nav class="context-tabs"><button data-context-tab="calendar">Upcoming</button><button data-context-tab="headlines">Releases</button><button data-context-tab="sessions">Sessions</button></nav><p id="market-context-status" class="news-source-status" role="status"></p><div id="market-news-notices"></div><section data-context-page="calendar"><p id="market-calendar-clock" class="news-source-status"></p><div id="market-native-calendar"></div><details class="news-explanation"><summary>Coverage &amp; reminders</summary><p id="market-calendar-coverage"></p><p>Amber: a watched release is within 10 minutes. Red: its scheduled time has arrived; actual figures are not confirmed. Blue: an official publication was observed. Date-only windows have no inferred announcement time.</p><p>Reminders use a macro watchlist, not a publisher impact rating. Enable News reminders in <a href="/notifications">Telegram settings ↗</a>.</p></details><details id="market-calendar-provider"><summary>Full provider calendar ↗</summary><p>Separate viewing feed with its own time zone. Forecast means economic consensus, not the next candle. This widget does not supply Candlex alerts.</p><div id="market-calendar-widget"></div><p><a href="https://www.tradingview.com/economic-calendar/" target="_blank" rel="noopener">TradingView ↗</a> · <a href="https://www.forexfactory.com/calendar" target="_blank" rel="noopener">Forex Factory ↗</a></p></details></section><section data-context-page="headlines" hidden><p id="news-coverage"></p><details><summary>Source status</summary><div id="market-news-sources"></div></details><div id="market-headlines"></div></section><section data-context-page="sessions" hidden><p>Weekday liquidity windows with each city’s daylight-saving rules. Crypto can trade throughout weekends; venue holidays differ.</p><p id="market-session-clock" class="news-source-status"></p><div id="market-sessions" class="market-session-grid"></div></section><p><a href="/settings#news">News protection settings ↗</a></p>';
 document.body.append(dialog);let payload=null,tab='calendar',busy=false,lastAttempt=0,lastRead=0,anchor=Date.now(),server=Date.now()*1000,opener=null;
 const now=()=>server+(Date.now()-anchor)*1000,time=us=>window.ChartClock?.format(us)||new Date(us/1000).toISOString();
 const text=(tag,value)=>{const node=document.createElement(tag);node.textContent=value;return node;};
 const safeURL=url=>{try{const u=new URL(url);return u.protocol==='https:'?u.href:null;}catch{return null;}};
 function calendar(){
  const v=window.ChartClock?.values?.();$('market-calendar-clock').textContent=(window.ChartClock?.label()||'UTC')+' · '+(v?.hour12?'12-hour':'24-hour')+' · official schedule';
  const box=$('market-native-calendar');box.replaceChildren();
  for(const e of (payload?.calendar?.events||[]).filter(e=>(e.end_us||e.at_us)>=now()-300e6).slice(0,25)){
   const a=document.createElement('article');a.className='news-event';a.append(text('small',e.end_us?ChartClock.range(e.at_us,e.end_us):time(e.at_us)),text('b',e.title));
   if(e.end_us)a.append(text('small','Date-only window · exact announcement time unknown'));
   if(!e.schedule_current)a.append(text('small','Schedule source unavailable or stale · reminders paused'));
   box.append(a);
  }
  if(!box.children.length)box.textContent='No current official events loaded. Coverage is partial; this does not mean there is no market news.';
  $('market-calendar-coverage').textContent=payload?.calendar?.coverage||'Official schedule unavailable.';
 }
 function sessions(){
  const stamp=now(),rows=ChartSessions.active(stamp),names=rows.filter(r=>r.active).map(r=>r.name);
  $('market-session-launch').textContent='Sessions · '+(names.join(' + ')||'weekday windows closed');$('market-session-launch').title='Weekday liquidity windows. Crypto can trade throughout weekends. '+rows.map(r=>r.name+': '+r.status+'; '+(r.active?'closes ':'opens ')+time(r.next_boundary_us)).join(' · ');
  if(!dialog.open||tab!=='sessions')return;
  $('market-session-clock').textContent='Now '+time(stamp)+' · your chart clock';
  $('market-sessions').replaceChildren(...rows.map(r=>{const a=document.createElement('article');a.append(text('b',r.name+' · '+r.status),text('p',(r.active?'Session: ':'Next session: ')+ChartClock.range(r.window_start_us,r.window_end_us)),text('small',(r.active?'Closes ':'Opens ')+time(r.next_boundary_us)));return a;}));
 }
 function headlines(){
  const h=payload?.headlines||{},box=$('market-headlines');box.replaceChildren();$('news-coverage').textContent=(h.coverage||'Official releases unavailable.')+' · source '+(h.status||'unavailable');
  $('market-news-sources').replaceChildren(...Object.values(h.sources||{}).map(s=>text('p',s.name+' · '+s.status+(s.fetched_us?' · '+time(s.fetched_us):''))));
  for(const row of h.items||[]){const a=document.createElement('article'),link=document.createElement('a');a.className='news-headline';link.href=safeURL(row.url)||'#';link.target='_blank';link.rel='noopener';link.textContent=row.title;a.append(text('small',time(row.published_us)+' · '+row.provider+' · '+row.category),link);box.append(a);}
  if(!h.items?.length)box.textContent='No cached official releases. This is not a complete news feed.';
 }
 function frame(){
  const box=$('market-calendar-widget'),expanded=dialog.open&&tab==='calendar'&&$('market-calendar-provider').open;dialog.classList.toggle('provider-expanded',expanded);
  if(!expanded){box.replaceChildren();return;}if(box.children.length)return;
  const f=document.createElement('iframe');f.title='Separate TradingView economic calendar';f.src='https://www.tradingview-widget.com/embed-widget/events/?locale=en#'+encodeURIComponent(JSON.stringify({colorTheme:'dark',isTransparent:false,countryFilter:'us,eu,gb',importanceFilter:'0,1',width:'100%',height:'100%'}));f.setAttribute('sandbox','allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox');f.referrerPolicy='strict-origin-when-cross-origin';box.append(f);
 }
 function awareness(){
  const state=NewsAwareness.evaluate(payload?.awareness,now(),Date.now()-lastRead<90000),button=$('market-news-launch');
  if(button.textContent!=='◷ '+state.label)button.textContent='◷ '+state.label;button.dataset.newsState=state.state;
  button.title=state.notices.map(r=>r.title+' · '+r.phase.replaceAll('_',' ')+' · '+time(r.at_us)).join('\n')||'Official macro watchlist · partial coverage · click for schedule';
  if(!dialog.open)return;
  $('market-context-status').textContent=state.state==='unavailable'?'Source check unavailable or stale · news reminders unconfirmed':payload?.calendar?.healthy?'Official schedules current · partial coverage':'Some official schedules unavailable · partial coverage';
  const box=$('market-news-notices');box.replaceChildren();
  for(const r of state.notices){const a=document.createElement('article');a.className='news-notice '+r.phase;a.append(text('b',r.phase==='scheduled_now'?'Scheduled now · actual not confirmed':r.phase==='upcoming'?'Upcoming release':r.phase==='published'?'Official publication observed':'Date-only risk window'),text('p',r.title),text('small',time(r.at_us)));box.append(a);}
 }
 function select(next){tab=next;for(const el of dialog.querySelectorAll('[data-context-page]'))el.hidden=el.dataset.contextPage!==tab;for(const b of dialog.querySelectorAll('[data-context-tab]'))b.setAttribute('aria-pressed',String(b.dataset.contextTab===tab));headlines();sessions();calendar();awareness();frame();}
 async function refresh(){
  if(document.hidden||busy||Date.now()-lastAttempt<30000)return;busy=true;lastAttempt=Date.now();
  try{const r=await fetch('/api/market-context',{cache:'no-store',signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error();const value=await r.json();if(!Number.isFinite(value.asof_us))throw Error();payload=value;server=value.asof_us;anchor=Date.now();lastRead=Date.now();if(dialog.open){headlines();calendar();}awareness();sessions();}
  catch{if(dialog.open)$('market-context-status').textContent='News check unavailable · retrying automatically';}finally{busy=false;}
 }
 function open(next,source){opener=source;if(!dialog.open)dialog.show();select(next);refresh();$('market-context-close').focus();}
 function close(){dialog.close();frame();opener?.focus?.();}
 $('market-news-launch').onclick=e=>open('calendar',e.currentTarget);$('market-session-launch').onclick=e=>open('sessions',e.currentTarget);$('market-context-close').onclick=close;$('market-calendar-provider').addEventListener('toggle',frame);
 dialog.querySelector('.context-tabs').onclick=e=>{const next=e.target.closest('[data-context-tab]')?.dataset.contextTab;if(next)select(next);};
 window.ChartPopovers?.register({element:dialog,visible:()=>dialog.open,triggers:()=>[$('market-news-launch'),$('market-session-launch')],close});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&dialog.open){e.preventDefault();close();}});
 window.addEventListener('chart-clock-change',()=>{sessions();if(dialog.open){calendar();headlines();awareness();}});
 const tick=()=>{if(document.hidden)return;awareness();sessions();refresh();};setInterval(tick,1000);document.addEventListener('visibilitychange',tick);window.addEventListener('online',()=>{lastAttempt=0;tick();});tick();
})();
