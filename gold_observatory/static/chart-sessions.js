"use strict";
(function(root){
 const definitions=[
  {id:'sydney',name:'Sydney',zone:'Australia/Sydney',start:8,end:17,color:'#ba9de0'},
  {id:'tokyo',name:'Tokyo',zone:'Asia/Tokyo',start:9,end:18,color:'#82b8ed'},
  {id:'london',name:'London',zone:'Europe/London',start:8,end:17,color:'#d2b47b'},
  {id:'new_york',name:'New York',zone:'America/New_York',start:8,end:17,color:'#71cbb1'}
 ];
 const formats=new Map(),day=86400000;
 function parts(ms,zone){let f=formats.get(zone);if(!f){f=new Intl.DateTimeFormat('en-GB',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});formats.set(zone,f);}return Object.fromEntries(f.formatToParts(new Date(ms)).filter(p=>p.type!=='literal').map(p=>[p.type,Number(p.value)]));}
 function localUtc(year,month,date,hour,zone){const target=Date.UTC(year,month-1,date,hour);let value=target;for(let i=0;i<3;i++){const p=parts(value,zone);value+=target-Date.UTC(p.year,p.month-1,p.day,p.hour,p.minute);}return value;}
 function active(us){return definitions.map(d=>{const p=parts(us/1000,d.zone),date=new Date(Date.UTC(p.year,p.month-1,p.day)),weekday=date.getUTCDay(),weekend=weekday===0||weekday===6,on=!weekend&&p.hour>=d.start&&p.hour<d.end;
  if(weekend||!on&&p.hour>=d.end)date.setUTCDate(date.getUTCDate()+1);while([0,6].includes(date.getUTCDay()))date.setUTCDate(date.getUTCDate()+1);
  const start=localUtc(date.getUTCFullYear(),date.getUTCMonth()+1,date.getUTCDate(),d.start,d.zone)*1000,end=localUtc(date.getUTCFullYear(),date.getUTCMonth()+1,date.getUTCDate(),d.end,d.zone)*1000;
  return {...d,active:on,status:on?'Active':weekend?'Weekend':p.hour<d.start?'Before session':'Session ended',window_start_us:start,window_end_us:end,next_boundary_us:on?end:start,local_clock:String(p.hour).padStart(2,'0')+':'+String(p.minute).padStart(2,'0')};});}
 function windows(from,to){if(!Number.isFinite(from)||!Number.isFinite(to)||to<=from||to-from>35*86400e6)return [];
  const result=[];for(let stamp=Math.floor(from/1000/day)*day-2*day;stamp<=to/1000+2*day;stamp+=day){const date=new Date(stamp);if([0,6].includes(date.getUTCDay()))continue;
   for(const d of definitions){const start=localUtc(date.getUTCFullYear(),date.getUTCMonth()+1,date.getUTCDate(),d.start,d.zone)*1000,end=localUtc(date.getUTCFullYear(),date.getUTCMonth()+1,date.getUTCDate(),d.end,d.zone)*1000;if(start<to&&end>from)result.push({...d,start_us:start,end_us:end});}
  }return result;
 }
 function mount({container,read,bars,coordinate,dirty,viewport,preferences,save}){
  const settings={enabled:true,sydney:true,tokyo:true,london:true,new_york:true,...preferences?.()},menu=document.createElement('details');menu.className='session-settings';menu.innerHTML='<summary>Trading sessions</summary>';
  const labels=new Map();for(const [key,label] of [['enabled','Show session shading'],...definitions.map(d=>[d.id,d.name])]){const row=document.createElement('label'),input=document.createElement('input'),text=document.createElement('span');input.type='checkbox';input.checked=settings[key]===true;input.dataset.session=key;input.onchange=()=>{settings[key]=input.checked;save?.({...settings});dirty();};text.textContent=label;row.append(input,text);menu.append(row);labels.set(key,text);}
  function refreshLabels(){const stamp=read()?.replay_context?bars().at(-1)?.end_us:Date.now()*1000;for(const r of active(stamp||Date.now()*1000))labels.get(r.id).textContent=r.name+' · '+(root.ChartClock?.range(r.window_start_us,r.window_end_us)||new Date(r.window_start_us/1000).toISOString());}
  menu.addEventListener('toggle',()=>{if(menu.open)refreshLabels();});root.addEventListener?.('chart-clock-change',refreshLabels);refreshLabels();
  const note=document.createElement('small');note.textContent='Weekday liquidity windows · DST adjusts automatically. Holidays and venue opening hours differ; crypto trades outside these sessions. Shading appears on views up to 35 days.';menu.append(note);container.append(menu);
  let cacheKey='',ranges=[];
  return {menu,settings,configure(values){if(!values)return;for(const input of menu.querySelectorAll('[data-session]')){const key=input.dataset.session;if(typeof values[key]==='boolean')input.checked=settings[key]=values[key];}},paint(ctx,w,h){if(!settings.enabled)return;const rows=bars();if(!rows.length)return;const visible=viewport?.(),from=visible?.from*1e6||rows[0].start_us,to=visible?.to*1e6||rows.at(-1).end_us;
   if(to-from>35*86400e6)return;const key=Math.floor(from/86400e6)+'/'+Math.ceil(to/86400e6);if(key!==cacheKey){cacheKey=key;ranges=windows(Math.floor(from/86400e6)*86400e6,Math.ceil(to/86400e6)*86400e6);}
   ctx.save();ctx.beginPath();ctx.rect(0,32,w,Math.max(0,h-32));ctx.clip();
   function at(t){let low=0,high=rows.length;while(low<high){const middle=(low+high)>>1;if(rows[middle].start_us<t)low=middle+1;else high=middle;}if(low===0||low===rows.length||rows[low].start_us===t)return coordinate(t);const a=rows[low-1].start_us,b=rows[low].start_us,x=coordinate(a),y=coordinate(b);return Number.isFinite(x)&&Number.isFinite(y)?x+(y-x)*(t-a)/(b-a):null;}
   for(const range of ranges){if(!settings[range.id]||range.end_us<=from||range.start_us>=to)continue;const a=at(range.start_us),b=at(range.end_us);if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a||b<0||a>w)continue;
    const x=Math.max(0,a),end=Math.min(w,b),lane=definitions.findIndex(d=>d.id===range.id);ctx.fillStyle=range.color;ctx.globalAlpha=.035;ctx.fillRect(x,32,end-x,h-32);ctx.globalAlpha=.5;ctx.fillRect(x,48+lane*3,end-x,2);ctx.globalAlpha=.75;ctx.font='10px Segoe UI';if(end-x>65)ctx.fillText(range.name,x+4,72+lane*12);
   }ctx.restore();},destroy(){root.removeEventListener?.('chart-clock-change',refreshLabels);menu.remove();}};
 }
 const api={definitions,active,windows,mount,localUtc};root.ChartSessions=api;if(typeof module==='object')module.exports=api;
})(typeof window==='object'?window:globalThis);
