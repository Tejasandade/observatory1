"use strict";
window.SignalCenter=(()=>{
 const $=id=>document.getElementById(id),button=$('desk-paper-icon');
 if(!button||!window.SignalPolicyDesk)return {ownsPaper:false};
 const state=SignalCenterState.create(),markets=['delta:BTCUSD','delta:PAXGUSD'];
 const dialog=document.createElement('dialog');dialog.className='signal-center-dialog';dialog.id='signal-center';dialog.setAttribute('aria-labelledby','signal-center-title');
 dialog.innerHTML='<div class="context-heading"><div><small>ALL MARKETS · PAPER TESTING</small><h2 id="signal-center-title">Signals</h2></div><button id="signal-center-close" aria-label="Close signals">×</button></div><nav class="context-tabs"><button data-signal-tab="active">Entries</button><button data-signal-tab="watch">Watchlist</button><button data-signal-tab="history">Paper trades</button></nav><p class="signal-mode-note">Strategy profitability is not validated. This desk provides paper-test candidates; no live-trade recommendation is established.</p><p class="signal-center-status" role="status"></p><details class="signal-center-pulse"></details><div class="signal-center-items"></div><div class="signal-center-history" hidden></div><p><button id="signal-chart-tools">Advanced chart analysis ↗</button> <a href="/notifications">Notification settings ↗</a></p>';
 document.body.append(dialog);button.replaceChildren(document.createTextNode('▤ Signals · all '),document.createElement('b'));button.title='All-market view of the same Chart setups engine · qualified entries and paper trades';
 const chartButton=$('desk-entry-icon');chartButton.hidden=true;
 let tab='active',opener=null,historyGeneration=0,historyRead=0,opening=false,lastPaint='';
 const el=s=>dialog.querySelector(s),time=t=>t?window.ChartClock?.format(t)||new Date(t/1000).toISOString():'Time unavailable';
 function text(tag,value,className){const node=document.createElement(tag);node.textContent=value;if(className)node.className=className;return node;}
 function quoteCheck(item,readiness,policy,check){
  if(check.id!=='quote'||check.status==='passed')return check;
  const {confirmed_us:confirmed,entry_low:low,entry_high:high,entry,entry_deadline_us:deadline}=readiness;
  const now=SignalPolicyDesk.serverNow(),side=item.side==='long'?'ask':'bid';
  const format=value=>value.toLocaleString('en-US',{maximumFractionDigits:8});
  const band=Number.isFinite(low)&&Number.isFinite(high)?` Allowed ${side} range ${format(low)}–${format(high)}.`:'';
  let detail;
  if(!confirmed)detail='Waiting for a confirming candle close before checking entry quotes.';
  else if(deadline&&now>=deadline)detail='The entry window has expired.';
  else if(!Number.isFinite(entry))detail=`No post-confirmation ${side} has been assessed yet.`;
  else if(Number.isFinite(low)&&Number.isFinite(high)&&(entry<low||entry>high)){
   detail=`Last assessed ${side} ${format(entry)} was ${entry<low?'below':'above'} the entry band.`;
  }else{
   const quote=policy?.brief;
   const stamps=[quote?.quote_event_us,quote?.quote_received_us];
   if(stamps.every(Number.isFinite)&&stamps.some(value=>value<=confirmed))detail='The assessed quote predates the confirmation.';
   else if(stamps.every(Number.isFinite)&&stamps.some(value=>now-value>5e6))detail=`The last assessed ${side} ${format(entry)} has aged past five seconds.`;
   else detail=`Waiting for fresh verification of the assessed ${side} ${format(entry)}.`;
  }
  return {...check,detail:detail+band};
 }
 const independent=()=>SignalPolicyDesk.snapshot()?.items.filter(x=>x.origin!=='client_thesis')||[];
 function openAnalysis(source){
  if(window.ChartWorkspaceLayout?.openAnalysis)window.ChartWorkspaceLayout.openAnalysis(source);
  else window.DeskPanels?.open('auto',source);
 }
 async function showSignal(instrument,frame){
  if(window.ChartWorkspaceLayout?.showSignal)return window.ChartWorkspaceLayout.showSignal(instrument,frame);
  if(window.ReplayWorkbench?.active?.())throw Error('Return this chart to live before opening a signal.');
  const market=$('instrument');
  if(![...market.options].some(o=>o.value===instrument))throw Error('This market is unavailable.');
  market.value=instrument;await window.setFrame(frame);
 }
 async function chart(item){
  if(opening)return;
  opening=true;
  try{await showSignal(item.instrument,item.timeframe);close();openAnalysis();}
  catch(e){el('.signal-center-status').textContent=e.message||'Could not open this chart.';}finally{opening=false;}
 }
 function row(item,history=false){
  const section=document.createElement('article');section.className='signal-center-row';
  const p=history?null:SignalPolicyDesk.policy(item.id),eligible=!!p?.paper_entry_eligible&&!p?.assessment_stale,r=item.readiness||{},economics=r.economics||{};
  if(!history&&item.stage==='paper_active'){
   const fresh=!!p&&!p.assessment_stale;
   section.append(text('b',item.instrument.split(':')[1]+' · '+item.timeframe+' · '+String(item.side||'').toUpperCase()),text('span',fresh?'Open paper simulation':'Last known paper position · status unconfirmed','signal-stage'),text('p',fresh?'An entry was already recorded. Track its stop, target and eventual exit; this is not a new entry instruction.':'Live status is stale. The position may have closed; wait for a fresh response or check Paper trades.'));
   const number=v=>Number.isFinite(v)?v.toLocaleString('en-US',{maximumFractionDigits:2}):'Unavailable';
   section.append(text('p','Recorded entry '+number(r.entry)+' · Stop '+number(r.stop)+' · Target '+number(r.target)),text('small','Entry recorded '+time(item.updated_us)));
   if(fresh)section.append(text('small','Latest status checked '+time(SignalPolicyDesk.snapshot()?.server_us)));
   const journal=text('button','Check paper trade / exit');journal.onclick=()=>open('history');section.append(journal);return section;
  }
  const label=history?(item.history_outcome==='resolved'?'Resolved paper trade':item.history_outcome==='open'?'Open paper trade':'Interrupted / unknown outcome'):r.step==='objective_before_entry'?'WATCH ENDED · objective observed before entry':item.stage==='paper_active'?'Recorded paper position':eligible?'PAPER ENTRY · experimental':p?.assessment_stale?'WAIT · entry checks need refreshing':economics.status==='infeasible'?'ECONOMICALLY BLOCKED · not an entry':economics.status==='blocked'?'COST REVIEW NEEDED · not an entry':({retest:'WATCH · waiting for held retest',confirmation:'WATCH · waiting for candle close',entry_checks:'WAIT · entry checks pending'}[r.step]||'WATCH · not an entry');
  section.append(text('b',item.instrument.split(':')[1]+' · '+item.timeframe+' · '+String(item.side||'').toUpperCase()),text('span',label,'signal-stage '+(eligible?'signal-eligible':'')));
  const blocked=['infeasible','blocked'].includes(economics.status);
  const reasons=blocked&&!eligible?economics.reason||'Review the cost and entry geometry before this setup can qualify.':p?.assessment_stale?'Wait for fresh checks before using this entry assessment.':r.next_condition||(p?.reasons?.length?p.reasons.join(' · '):item.reason||item.stage.replaceAll('_',' '));section.append(text('p',reasons),text('small',item.updated_us?'Setup updated '+time(item.updated_us):p?.assessed_us?'Checks assessed '+time(p.assessed_us):'Setup timestamp not supplied by this server'));
  if(r.watch_observation)section.append(text('small','Objective observed '+time(r.watch_observation.observed_us)+' · no trade recorded'));
  if(!history){
   if(economics.reason&&economics.reason!==reasons)section.append(text('p',economics.reason,'signal-economic-note'));
   if(eligible){const levels=document.createElement('dl');levels.className='signal-entry-levels';const number=v=>Number.isFinite(v)?v.toLocaleString('en-US',{maximumFractionDigits:2}):'Not assessed';for(const [name,value] of [['Assessed entry quote',number(r.entry)],['Stop',number(r.stop)],['Target',number(r.target)],['Scenario net R:R',Number.isFinite(r.net_rr)?r.net_rr.toFixed(2)+'R':'Not assessed'],['Assessment expires',time(r.valid_until_us)],['Entry window ends',time(r.entry_deadline_us)]]){const pair=document.createElement('div');pair.append(text('dt',name),text('dd',value));levels.append(pair);}section.append(levels,text('small','Rechecked from the exact quote. A passed checklist is not proven profitability.'));}
   const details=document.createElement('details');details.append(text('summary','What must pass before a paper entry?'));const list=document.createElement('ol');for(const original of r.checks||[]){const check=quoteCheck(item,r,p,original);const li=document.createElement('li');li.className='readiness-'+check.status;li.append(text('b',check.status.toUpperCase()+' · '+check.label),text('p',check.detail));list.append(li);}if(!list.children.length)list.append(text('li','Detailed checklist is awaiting the server update.'));details.append(list);if(p?.reasons?.length)details.append(text('p','Current blocking checks: '+p.reasons.join(' · ')));section.append(details);
  }
  const paper=item.paper||{};
  if(history){const value=Number.isFinite(paper.net_r)&&item.history_outcome==='resolved'?paper.net_r.toFixed(2)+'R after declared costs':item.history_outcome==='unknown'?'Outcome unknown; excluded from resolved performance':'Paper tracking open';section.append(text('p',value));if(paper.exit_us)section.append(text('small','Exit '+time(paper.exit_us)+(Number.isFinite(paper.exit)?' · '+paper.exit.toLocaleString('en-US',{maximumFractionDigits:2}):'')));}
  const open=text('button','Open chart ↗');open.onclick=()=>chart(item);section.append(open);return section;
 }
 function paint(){
  const snapshot=SignalPolicyDesk.snapshot(),items=independent(),eligible=items.filter(x=>{const p=SignalPolicyDesk.policy(x.id);return p?.paper_entry_eligible&&!p.assessment_stale;}),positions=items.filter(x=>x.stage==='paper_active'&&!x.readiness?.watch_observation&&!SignalPolicyDesk.policy(x.id)?.assessment_stale),badge=button.querySelector('b');
  const n=new Set([...eligible,...positions].map(i=>i.id)).size;badge.hidden=!n;badge.textContent=String(n);button.classList.toggle('has-signals',eligible.length>0);button.setAttribute('aria-label',`All-market signals: ${eligible.length} eligible entries, ${positions.length} recorded paper positions`);
  const watchItems=items.filter(i=>!SignalPolicyDesk.policy(i.id)?.paper_entry_eligible&&(i.stage!=='paper_active'||i.readiness?.watch_observation));dialog.querySelector('[data-signal-tab="watch"]').textContent='Watchlist'+(watchItems.length?' · '+watchItems.length:'');dialog.querySelector('[data-signal-tab="active"]').textContent='Entries'+(eligible.length?' · '+eligible.length:'');
  const developing=watchItems.filter(i=>!i.readiness?.watch_observation&&
    !['infeasible','blocked'].includes(i.readiness?.economics?.status));
  const parked=watchItems.filter(i=>!developing.includes(i));
  const sidesByMarket=new Map();
  for(const item of developing){
   if(item.side!=='long'&&item.side!=='short')continue;
   if(!sidesByMarket.has(item.instrument))sidesByMarket.set(item.instrument,new Set());
   sidesByMarket.get(item.instrument).add(item.side);
  }
  const conflicts=[...sidesByMarket].filter(([,sides])=>sides.size===2).map(([market])=>market.split(':').at(-1));
  if(!dialog.open||tab==='history')return;
  const signature=JSON.stringify([tab,snapshot?.server_us,items.map(i=>[i.id,i.stage,SignalPolicyDesk.policy(i.id)])]);if(lastPaint===signature)return;lastPaint=signature;
  el('.signal-center-status').textContent=!snapshot?'WAIT · signal checks unavailable; reconnecting':tab==='watch'?'WATCH ONLY · '+developing.length+' developing setups · '+parked.length+' blocked or ended':eligible.length?eligible.length+' experimental paper entries qualify at this assessment':positions.length?'No new paper entry · tracking '+positions.length+' open paper simulation(s)':'WAIT · No paper entry qualifies now.';
  const pulse=el('.signal-center-pulse');pulse.replaceChildren(text('summary','Engine status · '+(snapshot?.engine_status?.telegram?.state==='polling'?'scanning / Telegram polling':'check details')));
  for(const market of snapshot?.engine_status?.markets||[])pulse.append(text('p',market.instrument.split(':')[1]+' · '+market.state.replaceAll('_',' ')+' · '+market.ready_frames+'/6 engine horizons ready'+(market.reason?' · '+market.reason:'')));
  const worker=snapshot?.engine_status?.telegram;if(worker)pulse.append(text('small','Telegram · '+worker.state.replaceAll('_',' ')+(worker.error?' · '+worker.error:'')));
  const box=el('.signal-center-items');
  const openChecks=new Set([...box.querySelectorAll('article')]
    .filter(a=>a.querySelector('details')?.open).map(a=>a.dataset.source));
  const showParked=box.querySelector('.signal-parked')?.open||false;
  function card(item){
   const article=row(item);article.dataset.source=item.id;
   if(openChecks.has(item.id)&&article.querySelector('details'))article.querySelector('details').open=true;
   return article;
  }
  const shown=tab==='watch'?developing:items.filter(i=>SignalPolicyDesk.policy(i.id)?.paper_entry_eligible||
    i.stage==='paper_active'&&!i.readiness?.watch_observation);
  box.replaceChildren(...shown.map(card));
  if(tab==='watch'){
   const a=document.createElement('a');a.href='/notifications';
   a.textContent=(snapshot?.developing_notifications?'Watch-stage notifications enabled':'Optional watch-stage notifications are off')+' · settings ↗';
   box.prepend(a);
   if(conflicts.length)box.prepend(text('p',conflicts.join(', ')+' · Opposing watches are active. Each has its own trigger and timeframe. The watchlist has no combined direction for these markets.','signal-center-status'));
   if(parked.length){
    const details=document.createElement('details');details.className='signal-parked';details.open=showParked;
    details.append(text('summary','Blocked or ended watches · '+parked.length),...parked.map(card));
    box.append(details);
   }
  }
  else if(snapshot&&!eligible.length)box.append(text('p','Use the Watchlist to follow possible setups. A watch must confirm and pass every entry check before it can appear here. The forecast arrow is a separate research estimate.'));
  if(snapshot&&!items.length)box.append(text('p','Both markets are being scanned. No active independent setup.'));
 }
 async function history(){
  const generation=++historyGeneration;historyRead=Date.now();const box=el('.signal-center-history');box.replaceChildren(text('p','Loading recorded paper admissions across both assets…'));
  // Each asset fails independently. Never turn a failed request into an empty journal.
  const results=await Promise.allSettled(markets.map(async market=>{const r=await fetch('/api/autonomous/history?scope=paper&instrument='+encodeURIComponent(market),{cache:'no-store',signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error('Paper journal unavailable');const d=await r.json();if(d.instrument!==market||d.scope!=='paper'||!d.summary)throw Error('History protocol changed; refresh Candlex');return d;}));
  if(generation!==historyGeneration||!dialog.open||tab!=='history')return;box.replaceChildren();
  results.forEach((result,index)=>{const section=document.createElement('section');section.append(text('h3',markets[index].split(':')[1]));if(result.status==='rejected'){section.append(text('p','Journal could not be loaded. Retry without treating this as zero trades.'));box.append(section);return;}
   const d=result.value,s=d.summary;section.append(text('p',`${s.paper_trades} admissions · ${s.resolved} resolved · ${s.open} open · ${s.unknown} unknown`));
   const list=document.createElement('div');list.append(...d.items.map(i=>row(i,true)));section.append(list);
   const more=text('button','Load older '+markets[index].split(':')[1]+' trades');more.hidden=!d.next_cursor;let cursor=d.next_cursor;
   more.onclick=async()=>{more.disabled=true;try{const r=await fetch('/api/autonomous/history?scope=paper&instrument='+encodeURIComponent(markets[index])+'&before='+cursor,{cache:'no-store',signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error();const page=await r.json();if(page.instrument!==markets[index]||page.scope!=='paper')throw Error();if(generation!==historyGeneration)return;list.append(...page.items.map(i=>row(i,true)));cursor=page.next_cursor;more.hidden=!cursor;}catch{more.textContent='Load failed · retry';}finally{more.disabled=false;}};
   section.append(more);box.append(section);
  });
  const refresh=text('button','Refresh paper journal');refresh.onclick=history;box.append(refresh);
  const archive=document.createElement('details');archive.append(text('summary','Legacy plans archive · separate earlier engine'),text('p','Older manual and experimental plans use a separate ledger. They are not the independent BTC/PAXG trades above.'));const legacy=text('button','Open legacy tools');legacy.onclick=()=>{close();window.DeskPanels?.open('paper');};archive.append(legacy);box.append(archive);
 }
 function select(next){tab=next;lastPaint='';for(const b of dialog.querySelectorAll('[data-signal-tab]'))b.setAttribute('aria-pressed',String(b.dataset.signalTab===tab));el('.signal-center-items').hidden=el('.signal-center-pulse').hidden=tab==='history';el('.signal-center-history').hidden=tab!=='history';if(tab==='history'){el('.signal-center-status').textContent='Actual recorded paper admissions · both assets · unknown paths remain unknown';history();}else{historyGeneration++;paint();}}
 function open(next='active',source){opener=source||document.activeElement;lastPaint='';if(!dialog.open)dialog.show();select(next);SignalPolicyDesk.render(true);$('signal-center-close').focus();}
 function close(){historyGeneration++;dialog.close();opener?.focus?.();}
 async function openNotice(notice){
  try{
   await showSignal(notice.instrument,notice.timeframe||'5m');await SignalPolicyDesk.render(true);
   const current=independent().find(i=>i.id===notice.source_id),p=current&&SignalPolicyDesk.policy(current.id);
   open(current&&(current.stage==='paper_active'||p?.paper_entry_eligible&&!p?.assessment_stale)?'active':'watch');
   const row=current&&[...dialog.querySelectorAll('article')].find(n=>n.dataset.source===current.id);
   if(row){const parked=row.closest('.signal-parked');if(parked)parked.open=true;row.classList.add('signal-notice-focus');row.scrollIntoView({block:'nearest'});}
   else el('.signal-center-status').textContent='This notification is no longer an active setup. Current watchlist shown; no entry was authorized from this notice.';
  }catch(error){open('watch');el('.signal-center-status').textContent=error.message||'Could not open this setup. Current checks remain in Signals.';}
 }
 button.onclick=e=>open('active',e.currentTarget);$('signal-center-close').onclick=close;
 $('signal-chart-tools').onclick=e=>{close();openAnalysis(opener||e.currentTarget);};
 el('.context-tabs').onclick=e=>{const t=e.target.closest('[data-signal-tab]')?.dataset.signalTab;if(t)select(t);};
 window.ChartPopovers?.register({element:dialog,visible:()=>dialog.open,triggers:()=>[button],close});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&dialog.open){e.preventDefault();close();}});
 document.addEventListener('click',e=>{if(e.target.closest('a[href="#autonomous-history"],a[href="#paper-desk"],[data-desk-tab="paper"]')){e.preventDefault();e.stopImmediatePropagation();window.DeskPanels?.close();open('history',e.target);}},true);
 window.addEventListener('candlex-signal-decisions',()=>{const snapshot=SignalPolicyDesk.snapshot();if(snapshot){for(const i of state.update(independent(),SignalPolicyDesk.policy,SignalPolicyDesk.serverNow(),snapshot.developing_notifications))window.ChartNotifications?.notify({kind:'signal',id:i.id,source_id:i.id,timeframe:i.timeframe,notice_stage:i.notice_stage,instrument:i.instrument,label:i.timeframe+' '+i.side.toUpperCase(),reason:i.notice_stage==='paper'?'Recorded experimental paper entry':i.notice_stage==='eligible'?'Experimental paper-entry checks qualify · open Entries to recheck':'WATCH ONLY · not an entry. '+(i.readiness?.next_condition||'Wait for confirmation and all entry checks.')});}paint();});
 function tick(){if(document.hidden)return;SignalPolicyDesk.render(true);paint();if(dialog.open&&tab==='history'&&Date.now()-historyRead>30000)history();}
 setInterval(tick,1000);document.addEventListener('visibilitychange',tick);window.addEventListener('online',tick);window.addEventListener('chart-clock-change',()=>{if(dialog.open&&tab==='history')history();else paint();});
 const historyRoute=()=>{if(['#autonomous-history','#paper-desk'].includes(location.hash)){window.DeskPanels?.close();open('history');}};window.addEventListener('hashchange',historyRoute);historyRoute();tick();
 return {ownsPaper:true,open,openNotice};
})();
