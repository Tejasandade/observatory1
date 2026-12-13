"use strict";
window.ChartNotifications=(()=>{
 const inbox=NotificationInboxState.create();
 let audio=null,soundEnabled=false,soundButton,desktopButton,statusNode,telegramNode,dialog,button,badge,list,empty,toast,timer,opener;
 let watchPopups=false;
 try{watchPopups=localStorage.getItem('candlex-watch-popups')==='true';}catch{}
 const node=(tag,value,cls)=>{const n=document.createElement(tag);if(value)n.textContent=value;if(cls)n.className=cls;return n;};
 function beep(){
  if(!soundEnabled||!audio||audio.state!=='running')return false;
  for(let i=0;i<3;i++){const osc=audio.createOscillator(),gain=audio.createGain(),at=audio.currentTime+i*.22;osc.frequency.value=i===1?740:880;gain.gain.setValueAtTime(.0001,at);gain.gain.exponentialRampToValueAtTime(.13,at+.02);gain.gain.exponentialRampToValueAtTime(.0001,at+.16);osc.connect(gain);gain.connect(audio.destination);osc.start(at);osc.stop(at+.18);}return true;
 }
 const heading=a=>a.test?'Notification test':a.watch?'Watch update · not an entry':a.phase==='paper'?'Paper entry recorded':a.phase==='eligible'?'Paper entry checks qualify':'Price alert triggered';
 const identity=a=>[a.instrument.split(':').at(-1),a.label||a.timeframe].filter(Boolean).join(' · ');
 function closeToast(){clearTimeout(timer);toast?.remove();toast=null;}
 function close(){if(!dialog)return;dialog.hidden=true;button?.setAttribute('aria-expanded','false');opener?.focus?.();}
 function position(){const r=button.getBoundingClientRect();dialog.style.top=Math.max(8,Math.min(r.bottom+6,innerHeight-250))+'px';}
 function paint(){
  if(!button)return;const unread=inbox.unread();badge.hidden=!unread;badge.textContent=String(unread);button.setAttribute('aria-label','Activity inbox'+(unread?', '+unread+' unread':''));
  if(dialog.hidden)return;
  const items=inbox.items();empty.hidden=!!items.length;list.replaceChildren();
  for(const a of items){
   const row=node('article',null,'notification-row'+(a.read?'':' is-unread'));row.dataset.key=a.key;
   row.append(node('small',heading(a)),node('b',identity(a)));
   const when=node('span',window.ChartClock?.format(a.received*1000)||new Date(a.received).toLocaleTimeString());when.className='notification-time';row.append(when);
   const detail=node('details'),summary=node('summary','Details'+(a.updates>1?' · '+a.updates+' updates':''));detail.append(summary,node('p',a.reason||[a.label,a.price,a.basis].filter(v=>v!==null&&v!=='').join(' · ')));row.append(detail);
   const open=node('button',a.test?'Close test':a.watch?'Open watch':a.kind==='signal'?'Review entry':'Open alert');open.type='button';open.onclick=()=>openRecord(a);row.append(open);list.append(row);
  }
 }
 async function openRecord(a){
  inbox.read(a.key);closeToast();close();paint();if(a.test)return;
  if(a.source!=='thesis'&&(a.kind==='signal'||a.kind==='setup')&&window.SignalCenter?.openNotice){await SignalCenter.openNotice(a);return;}
  if(window.ReplayWorkbench?.active?.()){show();empty.hidden=false;empty.textContent='Return to live before changing the chart.';return;}
  try{
   const select=document.getElementById('instrument');if(![...(select?.options||[])].some(o=>o.value===a.instrument))throw Error('Market unavailable.');
   select.value=a.instrument;await window.setFrame(a.timeframe||document.getElementById('timeframe-select')?.value||'5m');if(a.source==='thesis')window.DeskPanels?.open('client');else document.getElementById('chart-alerts-button')?.click();
  }catch{show();empty.hidden=false;empty.textContent='Could not open this chart. The notification remains in Activity.';}
 }
 function init(){
  if(!dialog){
   const css=node('link');css.rel='stylesheet';css.href='/static/notification-inbox.css?v=87';document.head.append(css);
   dialog=node('section',null,'notification-inbox');dialog.id='notification-inbox';dialog.hidden=true;dialog.setAttribute('role','dialog');dialog.setAttribute('aria-label','Activity inbox');
   const header=node('div',null,'notification-heading'),title=node('div');title.append(node('small','ON THIS TAB'),node('h3','Activity'));
   const x=node('button','×');x.type='button';x.setAttribute('aria-label','Close activity');x.onclick=close;header.append(title,x);
   const note=node('p','Watch updates stay here quietly. Entries are rechecked when opened.','notification-intro');
   const controls=node('div',null,'notification-controls'),read=node('button','Mark read'),clear=node('button','Clear');read.onclick=()=>{inbox.markAllRead();paint();};clear.onclick=()=>{inbox.clear();closeToast();paint();};
   const label=node('label'),toggle=node('input');toggle.type='checkbox';toggle.checked=watchPopups;toggle.id='watch-popup-toggle';toggle.onchange=()=>{watchPopups=toggle.checked;try{localStorage.setItem('candlex-watch-popups',String(watchPopups));}catch{}};label.append(toggle,document.createTextNode(' Watch pop-ups'));
   controls.append(read,clear,label);list=node('div',null,'notification-list');empty=node('p','No new activity on this tab.','notification-empty');const settings=node('a','Delivery settings ↗');settings.href='/notifications';dialog.append(header,note,controls,empty,list,settings);document.body.append(dialog);
   document.addEventListener('keydown',e=>{if(e.key==='Escape'){close();closeToast();}});
   document.addEventListener('visibilitychange',()=>{if(document.hidden)closeToast();});
   document.addEventListener('pointerdown',e=>{if(!dialog.hidden&&!dialog.contains(e.target)&&!button?.contains(e.target))close();});
   window.addEventListener('resize',()=>{if(!dialog.hidden)position();});
  }
  const host=document.getElementById('chart-layout')||document.querySelector('.chart-panel>.toolbar');
  if(host){if(!button){button=node('button',null,'notification-inbox-trigger');button.id='chart-activity-inbox';button.type='button';button.setAttribute('aria-haspopup','dialog');button.setAttribute('aria-controls','notification-inbox');button.setAttribute('aria-expanded','false');badge=node('b');badge.hidden=true;button.append(document.createTextNode('◷ Activity '),badge);button.onclick=()=>dialog.hidden?show():close();}if(button.parentElement!==host)host.append(button);}
  paint();
 }
 function show(){init();opener=document.activeElement;dialog.hidden=false;button?.setAttribute('aria-expanded','true');if(button)position();paint();dialog.querySelector('button').focus();}
 function popup(a){
  if(a.watch&&toast?.dataset.priority==='important')return;
  closeToast();toast=node('section',null,'notification-toast');toast.setAttribute('role','status');toast.setAttribute('aria-live','polite');toast.append(node('small',heading(a)),node('b',identity(a)));
  toast.dataset.priority=a.priority;
  const actions=node('div'),open=node('button',a.watch?'Open watch':'Review'),dismiss=node('button','×');open.type=dismiss.type='button';open.onclick=()=>openRecord(a);dismiss.setAttribute('aria-label','Dismiss notification');dismiss.onclick=closeToast;actions.append(open,dismiss);toast.append(actions);document.body.append(toast);timer=setTimeout(closeToast,a.watch?4000:9000);
 }
 function notify(a,test=false){
  init();const row=inbox.push(a,test);if(!row)return;paint();const interrupt=row.priority==='important'||watchPopups&&row.updates===1;
  if(interrupt&&!document.hidden)popup(row);
  if(interrupt){beep();if(window.Notification&&Notification.permission==='granted')try{const n=new Notification('Candlex · '+heading(row),{body:identity(row),tag:'candlex-'+row.group});n.onclick=()=>{window.focus();openRecord(row);n.close();};}catch{}}
  if(statusNode)statusNode.textContent=interrupt?'Compact notice shown briefly. Full details are in Activity.':'Watch update saved in Activity; watch pop-ups are off.';
 }
 function mount(panel){
  init();const box=node('div',null,'alert-delivery-controls');soundButton=node('button','Enable sound');soundButton.id='alert-enable-sound';soundButton.type='button';
  soundButton.onclick=async()=>{if(soundEnabled){soundEnabled=false;soundButton.textContent='Enable sound';statusNode.textContent='Browser alert sound muted.';return;}try{audio??=new(window.AudioContext||window.webkitAudioContext)();await audio.resume();soundEnabled=true;beep();soundButton.textContent='Mute sound';statusNode.textContent='Sound ready for entry and price notices. Watches stay quiet unless enabled in Activity.';}catch{statusNode.textContent='Sound unavailable in this browser.';}};
  desktopButton=node('button','Enable desktop notifications');desktopButton.id='alert-enable-desktop';desktopButton.type='button';desktopButton.onclick=async()=>{if(!window.Notification){statusNode.textContent='Desktop notifications unsupported here; use Telegram.';return;}try{const p=await Notification.requestPermission();desktopButton.textContent=p==='granted'?'Desktop enabled':'Desktop '+p;statusNode.textContent='Desktop '+p+'. Telegram delivery is independent.';}catch{statusNode.textContent='Desktop notifications unavailable; use Telegram.';}};
  const test=node('button','Test browser alert');test.id='alert-test-browser';test.type='button';test.onclick=()=>notify({id:'test-'+Date.now(),instrument:'Notification test',label:'No market trigger'},true);
  statusNode=node('small','Watch updates go to Activity. Entry and price notices expire automatically.');statusNode.id='alert-browser-status';telegramNode=node('small','Checking Telegram delivery…');telegramNode.id='alert-telegram-status';const settings=node('a','Delivery settings ↗');settings.href='/notifications';box.append(soundButton,desktopButton,test,statusNode,telegramNode,settings);panel.querySelector('#chart-alert-form').before(box);
 }
 function status(t){if(telegramNode)telegramNode.textContent=t?.connected?`Telegram connected · account-based routing · ${t.error||'delivery worker ready'}`:t?.configured?'Telegram waiting for private chat pairing.':'Telegram not configured.';}
 document.addEventListener('DOMContentLoaded',init);
 return {mount,notify,status,open:show};
})();
