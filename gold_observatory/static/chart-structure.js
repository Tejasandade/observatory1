"use strict";
// Closed-candle observations, shared by every chart. No signal/order authority.
(function(root){
 const MAX_BARS=10000;
 const defaults={bos:false,mss:false,swings:false,sweeps:false,equal:false,liquidity:false,fvg:false,ob:false,breaker:false,range:false,history:true,length:3,limit:30};
 const finite=Number.isFinite;
 function analyse(input,{length=3,tick=.01,asof=Infinity}={}){
  length=[2,3,5,10].includes(Number(length))?Number(length):3;tick=finite(tick)&&tick>0?tick:.01;
  const source=input.slice(-MAX_BARS),events=[],zones=[],pivots=[],liquidity=[],interruptions=[];let segment=[],activeZones=[],activePools=[],high=null,low=null,trend=0,gaps=0,previous=null;
  const addZone=z=>{zones.push(z);activeZones.push(z);};
  function interrupt(time,known){interruptions.push({start_us:time,known_us:known});for(const z of activeZones){z.end_us=time;z.end_known_us=known;z.status='gap';}activeZones=[];for(const p of activePools){p.end_us=time;p.end_known_us=known;p.status='unknown_gap';}activePools=[];}
  const event=(kind,c,level,extra={})=>events.push({kind,start_us:c.start_us,known_us:c.end_us,price:level?.price??c.close,from_us:level?.confirmed_start_us??c.start_us,...extra});
  for(const c of source){
   if(c.complete===false||c.chart_preview||c.end_us>asof)continue;
   const valid=c.complete!==false&&!c.chart_preview&&c.coverage_complete!==false&&[c.start_us,c.end_us,c.open,c.high,c.low,c.close].every(finite)&&c.end_us<=asof&&c.end_us>c.start_us&&c.low>0&&c.low<=Math.min(c.open,c.close)&&c.high>=Math.max(c.open,c.close);
   if(!valid){if(c.end_us<=asof){segment=[];high=low=null;trend=0;previous=null;gaps++;interrupt(c.start_us,c.end_us);}continue;}
   if(previous&&previous.end_us!==c.start_us){segment=[];high=low=null;trend=0;gaps++;interrupt(previous.end_us,c.end_us);}
   // Retire/mitigate only on subsequent closed candles, never on formation.
   const breakers=[];
   for(const z of activeZones){if(z.end_us||z.known_us>c.start_us)continue;
    if(z.kind==='FVG'){
     if(z.direction==='up'?c.low<=z.lower:c.high>=z.upper){z.end_us=c.start_us;z.end_known_us=c.end_us;z.status='filled';}
     else if(z.direction==='up'?c.low<z.upper:c.high>z.lower){z.status='touched';z.touched_us??=c.end_us;}
    }else if(z.kind==='OB proxy'||z.kind==='Breaker proxy'){
     if(z.direction==='up'?c.close<z.lower-tick/2:c.close>z.upper+tick/2){z.end_us=c.start_us;z.end_known_us=c.end_us;z.status='invalidated';if(z.kind==='OB proxy')breakers.push({...z,kind:'Breaker proxy',direction:z.direction==='up'?'down':'up',start_us:c.start_us,known_us:c.end_us,end_us:null,end_known_us:null,touched_us:null,status:'open'});}
    }
   }
   activeZones=activeZones.filter(z=>!z.end_us);breakers.forEach(addZone);
   // Track every confirmed swing, including superseded structure pivots. A
   // candle trading through one retires that inferred pool; it is not a stop fill.
   for(const p of activePools){if(p.known_us>c.start_us)continue;const taken=p.side==='high'?c.high>p.price+tick/2:c.low<p.price-tick/2;if(taken){p.end_us=c.start_us;p.end_known_us=c.end_us;p.status=(p.side==='high'?c.close<=p.price:c.close>=p.price)?'swept':'traded_through';}}
   activePools=activePools.filter(p=>!p.end_us);
   const ranges=segment.slice(-14).map((r,i,a)=>Math.max(r.high-r.low,i?Math.abs(r.high-a[i-1].close):0,i?Math.abs(r.low-a[i-1].close):0)),atr=ranges.reduce((a,b)=>a+b,0)/(ranges.length||1),span=c.high-c.low;
   const displaced=ranges.length>=10&&span>=atr*1.5&&Math.abs(c.close-c.open)>=span*.6;
   for(const [direction,p] of [['up',high],['down',low]]){
    if(!p||p.broken)continue;const crossed=direction==='up'?c.close>p.price+tick/2:c.close<p.price-tick/2;
    if(crossed){
     const side=direction==='up'?1:-1,reversal=trend&&trend!==side,kind=reversal?(displaced?'MSS':'CHoCH'):trend?'BOS':'Break';
     event(kind,c,p,{direction,pivot_us:p.start_us,displaced});p.broken=true;trend=side;
     const origin=[...segment.slice(-20)].reverse().find(r=>direction==='up'?r.close<r.open:r.close>r.open);
     if(origin)addZone({kind:'OB proxy',direction,lower:origin.low,upper:origin.high,origin_us:origin.start_us,start_us:c.start_us,known_us:c.end_us,status:'open'});
    }else if(!p.swept&&(direction==='up'?c.high>p.price+tick/2&&c.close<=p.price:c.low<p.price-tick/2&&c.close>=p.price)){
     event(direction==='up'?'BSL sweep':'SSL sweep',c,p,{direction:direction==='up'?'down':'up',pivot_us:p.start_us});p.swept=true;
    }
   }
   segment.push(c);previous=c;
   if(segment.length>=3){const a=segment.at(-3);if(c.low>a.high+tick/2)addZone({kind:'FVG',direction:'up',lower:a.high,upper:c.low,start_us:c.start_us,known_us:c.end_us,status:'open'});else if(c.high<a.low-tick/2)addZone({kind:'FVG',direction:'down',lower:c.high,upper:a.low,start_us:c.start_us,known_us:c.end_us,status:'open'});}
   // A pivot becomes known length bars later; annotations start at confirmation.
   if(segment.length>=length*2+1){const window=segment.slice(-length*2-1),p=window[length];
    // Equal extremes use the rightmost candle of a plateau, deterministically.
    for(const side of ['high','low'])if(window.every((r,i)=>{
     if(i===length)return true;
     return side==='high'?(i<length?p.high>=r.high:p.high>r.high):(i<length?p.low<=r.low:p.low<r.low);
    })){
     const value=side==='high'?p.high:p.low,old=side==='high'?high:low;
     const pivot={side,price:value,start_us:p.start_us,confirmed_start_us:c.start_us,known_us:c.end_us,broken:false,swept:false};
     pivots.push(pivot);if(old&&Math.abs(old.price-value)<=tick*2)event(side==='high'?'EQH':'EQL',c,old,{direction:side==='high'?'down':'up',price:(old.price+value)/2,pivot_us:p.start_us});
     const pool={side,price:value,pivot_us:p.start_us,start_us:c.start_us,known_us:c.end_us,status:'untaken'};liquidity.push(pool);activePools.push(pool);
     if(side==='high')high=pivot;else low=pivot;
    }
   }
   // Bounded live tracking, without erasing old display history or pretending
   // that an evicted open zone was filled. Its later state becomes unknown.
   while(activeZones.length>240){const z=activeZones.shift();z.end_us=c.start_us;z.end_known_us=c.end_us;z.status='tracking_limit';}
   if(segment.length>Math.max(32,length*2+1))segment.splice(0,segment.length-Math.max(32,length*2+1));
  }
  const range=high&&low&&high.price>low.price?{upper:high.price,lower:low.price,start_us:Math.max(high.confirmed_start_us,low.confirmed_start_us),known_us:Math.max(high.known_us,low.known_us)}:null;
  return {events,zones,pivots,liquidity,interruptions,range,gaps,bars:source.length,through_us:previous?.end_us??null,length,truncated:input.length>MAX_BARS};
 }
 function stateAt(z,asof){if(z.end_known_us&&z.end_known_us<=asof)return z.status;return z.touched_us&&z.touched_us<=asof?'touched':'open';}
 function poolsAt(result,asof,mark,tick=.01){const groups=[];for(const p of result.liquidity||[]){if(p.known_us>asof||p.end_known_us&&p.end_known_us<=asof||!(p.side==='high'?p.price>=mark:p.price<=mark))continue;const old=groups.find(x=>x.side===p.side&&Math.abs(x.price-p.price)<=tick*2);if(old){old.count++;old.price=(old.price*(old.count-1)+p.price)/old.count;old.start_us=Math.min(old.start_us,p.start_us);}else groups.push({...p,count:1});}return groups.sort((a,b)=>Math.abs(a.price-mark)-Math.abs(b.price-mark));}
 function rangeAt(pivots,asof,interruptions=[]){const after=interruptions.filter(g=>g.known_us<=asof).at(-1)?.known_us??0;let high=null,low=null;for(const p of pivots){if(p.known_us>asof||p.known_us<=after)continue;if(p.side==='high')high=p;else low=p;}return high&&low&&high.price>low.price?{upper:high.price,lower:low.price,start_us:Math.max(high.confirmed_start_us,low.confirmed_start_us)}:null;}
 function mount({container,read,bars,coordinate,price,dirty,key='main',preferences,save,viewport,focus,history}){
  let saved={};try{saved=preferences?.()||JSON.parse(localStorage.getItem('candlex-structure-'+key)||'{}');}catch{}
  const settings={...defaults,...saved},menu=document.createElement('details');menu.className='structure-settings';
  menu.innerHTML='<summary>SMC / ICT · market structure</summary><div class="structure-options"></div>';
  const box=menu.querySelector('div'),labels={bos:'BOS · continuation breaks',mss:'MSS / CHoCH · reversal breaks',swings:'Confirmed swing levels',liquidity:'Swing liquidity · inferred BSL / SSL',sweeps:'Liquidity sweeps · wick & reclaim',equal:'Equal highs / lows · within 2 ticks',fvg:'Fair value gaps',ob:'Order block proxies',breaker:'Breaker proxies',range:'Premium / discount range'};
  const persist=()=>{if(save)save({...settings});else try{localStorage.setItem('candlex-structure-'+key,JSON.stringify(settings));}catch{}signature='';checked=false;dirty();};
  const sessions=root.ChartSessions?.mount({container,read,bars,coordinate,dirty,viewport,preferences:()=>settings.sessions||{},save:value=>{settings.sessions=value;persist();}});
  const preset=document.createElement('div');preset.className='structure-presets';
  for(const name of ['Structure','Liquidity','Clear']){const b=document.createElement('button');b.type='button';b.textContent=name;b.onclick=()=>{const enabled=name==='Structure'?['bos','mss','sweeps']:name==='Liquidity'?['liquidity','equal','sweeps']:[];for(const k of Object.keys(labels)){settings[k]=enabled.includes(k);box.querySelector('[data-structure="'+k+'"]').checked=settings[k];}persist();};preset.append(b);}box.append(preset);
  for(const [k,text] of Object.entries(labels)){const l=document.createElement('label'),i=document.createElement('input');i.type='checkbox';i.dataset.structure=k;i.checked=settings[k]===true;i.onchange=()=>{settings[k]=i.checked;persist();};l.append(i,document.createTextNode(text));box.append(l);}
  for(const [k,title,values] of [['length','Swing confirmation',[2,3,5,10]],['limit','Annotations per visible layer',[15,30,60,120,240]]]){const l=document.createElement('label'),s=document.createElement('select');s.dataset.structure=k;for(const n of values)s.append(new Option(k==='length'?n+' bars each side':String(n),n));s.value=String(values.includes(Number(settings[k]))?settings[k]:defaults[k]);settings[k]=Number(s.value);s.onchange=()=>{settings[k]=Number(s.value);explain();persist();};l.append(document.createTextNode(title),s);box.append(l);}
  const help=document.createElement('small');help.className='structure-swing-help';box.append(help);
  function explain(){const first=bars().find(c=>c.complete!==false),frame=read()?.timeframe||'',seconds=first?(first.end_us-first.start_us)*settings.length/1e6:null;let delay=' Confirmation waits for the right-side closes.';if(frame.endsWith('t'))delay=' Confirmation waits for '+settings.length+' completed trade bars; elapsed time varies.';else if(frame.endsWith('M'))delay=' Confirmation waits for '+settings.length+' calendar bars; elapsed time varies by month.';else if(finite(seconds)&&seconds>0){const [unit,divisor]=seconds>=86400?['days',86400]:seconds>=3600?['hours',3600]:seconds>=60?['minutes',60]:['seconds',1];delay=' Confirmation delay: '+(seconds/divisor).toLocaleString('en-US',{maximumFractionDigits:2})+' '+unit+' on this chart.';}help.textContent=settings.length+' closed bars before and '+settings.length+' after a pivot.'+delay;}
  const historyToggle=document.createElement('label'),historyInput=document.createElement('input');historyInput.type='checkbox';historyInput.dataset.structure='history';historyInput.checked=settings.history===true;historyInput.onchange=()=>{settings.history=historyInput.checked;persist();};historyToggle.append(historyInput,document.createTextNode('Historical zones · include filled / invalidated'));box.append(historyToggle);
  const navigation=document.createElement('div');navigation.className='structure-navigation';
  if(focus)for(const [text,direction] of [['◀ Older structure',-1],['Newer structure ▶',1]]){const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=()=>navigate(direction);navigation.append(b);}
  if(history){const b=document.createElement('button');b.type='button';b.textContent='Load / jump to older candles';b.onclick=()=>{menu.open=false;history();};navigation.append(b);}box.append(navigation);
  const historyHelp=document.createElement('small');historyHelp.textContent='The limit applies inside the visible window, per layer—not to candle history. Pan left or use History to load older candles. Only loaded candles are analysed, up to 10,000. Liquidity and range use the last visible close. BSL/SSL are inferred swing liquidity, not observed stop orders.';box.append(historyHelp);
  const note=document.createElement('small');note.textContent='Closed candles only. BOS: close through a confirmed swing with the prior break direction. CHoCH: opposite break; MSS also needs a body ≥60% of range and range ≥1.5× prior 14-bar mean true range (≥10 bars). First break is neutral. Swings need bars on both sides. OB / breakers are measured proxies. These are observations, not forecast probabilities.';box.append(note);
  const status=document.createElement('small');status.className='structure-status';box.append(status);container.append(menu);
  let signature='',result=null,checked=false,sceneCache=null;
  function current(){if(!Object.keys(labels).some(k=>settings[k]))return null;if(checked)return result;checked=true;const rows=bars().slice(-MAX_BARS),s=read(),tick=Number(s?.product?.tick_size)||.01,asof=s?.replay_context?rows.at(-1)?.end_us??0:s?.live?.server_us??s?.server_us??Infinity;
   const next=[s?.instrument,s?.timeframe,settings.length,tick,rows.filter(c=>c.end_us<=asof).map(c=>[c.start_us,c.end_us,c.open,c.high,c.low,c.close,c.complete,c.chart_preview,c.coverage_complete]).join('|')].join('/');
   if(signature!==next){signature=next;result=analyse(rows,{length:settings.length,tick,asof});sceneCache=null;explain();status.textContent=result.through_us?result.bars+' loaded bars · '+result.gaps+' gap(s) · known at candle close':'Waiting for confirmed candles';}return result;
  }
  function enabledEvent(e){return ['BOS','Break'].includes(e.kind)?settings.bos:['MSS','CHoCH'].includes(e.kind)?settings.mss:e.kind.startsWith('EQ')?settings.equal:settings.sweeps;}
  function enabledZone(z){return z.kind==='FVG'?settings.fvg:z.kind==='OB proxy'?settings.ob:settings.breaker;}
  function windowRows(){const all=bars().slice(-MAX_BARS),v=viewport?.(),step=all.at(-1)?all.at(-1).end_us-all.at(-1).start_us:1;return {all,from:finite(v?.from)?v.from*1e6:all[0]?.start_us??0,to:finite(v?.to)?v.to*1e6+step:all.at(-1)?.end_us??0};}
  function scene(r){const {all,from,to}=windowRows(),asof=Math.min(to,r.through_us??0),key=from+'/'+to+'/'+asof+'/'+JSON.stringify(settings);if(sceneCache?.result===r&&sceneCache.key===key)return sceneCache;
   const observed=all.filter(c=>c.complete!==false&&!c.chart_preview&&c.end_us<=asof),last=observed.at(-1),tick=Number(read()?.product?.tick_size)||.01;
   const ev=r.events.filter(e=>enabledEvent(e)&&e.known_us<=asof&&e.start_us>=from&&e.start_us<to),zones=r.zones.filter(z=>enabledZone(z)&&z.known_us<=asof&&z.start_us<to&&(!z.end_known_us||z.end_known_us>asof||z.end_us>=from)&&(settings.history||!z.end_known_us||z.end_known_us>asof));
   return sceneCache={result:r,key,from,to,asof,last,events:ev.slice(-settings.limit),zones:zones.slice(-settings.limit),eventCount:ev.length,zoneCount:zones.length,visibleBars:observed.filter(c=>c.end_us>=from).length,pools:last?poolsAt(r,asof,last.close,tick):[],range:rangeAt(r.pivots,asof,r.interruptions)};
  }
  function navigate(direction){const r=current();if(!r)return;const {from,to}=windowRows(),points=[...r.events.filter(enabledEvent),...r.zones.filter(enabledZone),...(settings.liquidity||settings.swings?r.liquidity:[])].map(x=>x.start_us).sort((a,b)=>a-b),target=direction<0?points.filter(t=>t<from).at(-1):points.find(t=>t>to);if(finite(target)){focus(target);dirty();}else{status.textContent=direction<0?'No earlier annotation in loaded candles. Load earlier history.':'No newer annotation in the loaded/revealed candles.';if(direction<0&&history)history();}}
  function paint(ctx,w,h){sessions?.paint(ctx,w,h);const r=current();if(!r)return;const view=scene(r),colors=root.ChartAppearance?.palette()||{green:'#71cbb1',red:'#ec8d8d',gold:'#d2b47b',blue:'#82b8ed'},occupied=[];
   ctx.save();ctx.beginPath();ctx.rect(0,32,w,Math.max(0,h-32));ctx.clip();ctx.lineWidth=1;
   function label(text,x,y,color){ctx.font='10px Segoe UI';const width=ctx.measureText(text).width+8;x=Math.max(5,Math.min(w-width-5,x));y=Math.max(48,Math.min(h-12,y));if(occupied.some(p=>Math.abs(p.y-y)<13&&x<p.x+p.w&&x+width>p.x))return;occupied.push({x,y,w:width});ctx.fillStyle=(root.ChartAppearance?.values().background||'#11191e')+'e8';ctx.fillRect(x-3,y-11,width,15);ctx.fillStyle=color;ctx.fillText(text,x,y);}
   function horizontal(a,b,v,color,dashed,text){const x=coordinate(a),end=b?coordinate(b):w,y=price(v);if(![x,end,y].every(finite)||end<0||x>w||y<32||y>h)return;ctx.strokeStyle=color;ctx.setLineDash(dashed?[4,4]:[]);ctx.beginPath();ctx.moveTo(Math.max(0,x),y);ctx.lineTo(Math.min(w,end),y);ctx.stroke();ctx.setLineDash([]);if(text)label(text,Math.max(5,x)+4,y-4,color);}
   const through=view.last?.end_us;
   for(const z of view.zones){const state=stateAt(z,view.asof),done=z.end_known_us&&z.end_known_us<=view.asof,end=done?z.end_us:through,x=coordinate(z.start_us),right=coordinate(end),hi=price(z.upper),lo=price(z.lower);if(![x,right,hi,lo].every(finite)||x>w||right<0||lo<32||hi>h)continue;const c=colors[z.direction==='up'?'green':'red'],left=Math.max(0,x),width=Math.max(1,Math.min(w,right)-left);ctx.fillStyle=c+(done?'09':'16');ctx.fillRect(left,hi,width,Math.max(1,lo-hi));horizontal(z.start_us,end,z.upper,c+(done?'77':'bb'),true,z.kind+(state!=='open'?' · '+state.replaceAll('_',' '):''));horizontal(z.start_us,end,z.lower,c+'77',true);}
   if(settings.range&&view.range){const z=view.range,mid=(z.upper+z.lower)/2;horizontal(z.start_us,through,z.upper,colors.gold,true,'Premium · swing high');horizontal(z.start_us,through,mid,colors.gold,true,'Equilibrium · 50%');horizontal(z.start_us,through,z.lower,colors.gold,true,'Discount · swing low');}
   if(settings.swings&&!settings.liquidity)for(const p of view.pools.slice(0,4))horizontal(p.start_us,through,p.price,colors.blue+'aa',true,p.side==='high'?'Swing high':'Swing low');
   if(settings.liquidity){const count={high:0,low:0};for(const p of view.pools){const y=price(p.price);if(!finite(y)||y<48||y>h-15||count[p.side]>=3)continue;count[p.side]++;const color=p.side==='high'?colors.blue:colors.gold,x=coordinate(p.start_us),right=coordinate(through);if(![x,right].every(finite))continue;ctx.strokeStyle=color+'b0';ctx.setLineDash([2,5]);ctx.beginPath();ctx.moveTo(Math.max(0,x),y);ctx.lineTo(Math.min(w,right),y);ctx.stroke();ctx.setLineDash([]);label((p.side==='high'?'BSL':'SSL')+' · '+(p.count>1?(p.side==='high'?'EQH':'EQL')+' ×'+p.count:'swing')+' (inferred)',Math.max(5,Math.min(w-180,right-170)),y-4,color);}}
   for(const e of view.events)horizontal(e.from_us,e.start_us,e.price,colors[e.direction==='up'?'green':'red'],e.kind!=='BOS',e.kind+(e.direction==='up'?' ↑':' ↓'));
   const text=r.bars.toLocaleString()+' loaded bars · '+view.visibleBars+' visible closed · '+view.eventCount+' events / '+view.zoneCount+' zones in window · cap '+settings.limit+' per layer'+(r.gaps?' · '+r.gaps+' gap(s)':'')+' · state at the last visible close';if(status.textContent!==text)status.textContent=text;
   ctx.restore();
  }
  explain();return {paint,current,view(){const r=current();return r?scene(r):null;},settings,menu,configure(values){for(const el of box.querySelectorAll("[data-structure]")){const k=el.dataset.structure,v=values?.[k];if(v===undefined)continue;if(el.type==="checkbox"){el.checked=v===true;settings[k]=el.checked;}else if([...el.options].some(o=>Number(o.value)===Number(v))){el.value=String(v);settings[k]=Number(v);}}sessions?.configure(values?.sessions);if(sessions)settings.sessions={...sessions.settings};explain();persist();},changed(){checked=false;},reset(){signature='';result=null;checked=false;sceneCache=null;},destroy(){sessions?.destroy();menu.remove();}};
 }
 const api={analyse,mount,defaults,stateAt,poolsAt,rangeAt,MAX_BARS};root.ChartStructure=api;if(typeof module==='object')module.exports=api;
})(typeof window==='object'?window:globalThis);
