"use strict";
// On-demand, pane-owned historical evidence. No model state or live mutations.
window.ChartEvidence=(()=>{
 function mount({panel,toolbar,read,bars,viewport}){
  const menu=document.createElement('details');menu.className='workbench-menu chart-evidence-menu';menu.innerHTML='<summary>Coverage</summary><div class="pane-inspector"><strong>Saved market data</strong><p class="evidence-status">Open to check this chart window.</p><button class="evidence-refresh">Check visible window</button><div class="evidence-map"></div><p>Candles · executions · depth. Filled cells show stored observations; gaps stay unavailable.</p><button class="evidence-audit">Audit selected candle</button><div class="evidence-audit-body"></div></div>';toolbar.append(menu);
  const q=s=>menu.querySelector(s),status=q('.evidence-status'),map=q('.evidence-map'),body=q('.evidence-audit-body');let selected=null,request=null,auditRequest=null,key='',closed=false;
  const native=new Set(['1m','5m','15m','1h','4h','1d']);
  const stamp=t=>window.ChartClock?.format?.(t)||new Date(t/1000).toISOString();
  const line=(parent,text)=>{const p=document.createElement('p');p.textContent=text;parent.append(p);return p;};
  function position(){if(!menu.open)return;const box=q('.pane-inspector'),r=menu.querySelector('summary').getBoundingClientRect();box.style.position='fixed';box.style.maxHeight=Math.max(150,innerHeight-24)+'px';box.style.left=Math.max(8,Math.min(r.left,innerWidth-box.offsetWidth-8))+'px';box.style.top=(r.bottom+box.offsetHeight+8<innerHeight?r.bottom+5:Math.max(8,r.top-box.offsetHeight-5))+'px';}
  async function audit(){
   const s=read(),c=selected||bars().filter(b=>b.complete!==false).at(-1);auditRequest?.abort();body.replaceChildren();if(!s||!c)return;
   if(c.complete===false){line(body,'This candle is forming. Provider values may change until close.');return;}
   const controller=auditRequest=new AbortController(),timeout=setTimeout(()=>controller.abort(),8000);line(body,'Reading saved revisions…');
   const current=s.instrument+'/'+s.timeframe;
   try{const params=new URLSearchParams({instrument:s.instrument,timeframe:s.timeframe,start:c.start_us});const response=await fetch('/api/candle-audit?'+params,{signal:controller.signal});if(!response.ok)throw Error('Candle audit unavailable');const result=await response.json();if(closed||auditRequest!==controller||current!==read()?.instrument+'/'+read()?.timeframe)return;body.replaceChildren();line(body,stamp(c.start_us));line(body,result.message||'Stored provider revisions');
    for(const r of (result.revisions||[]).slice(-20))line(body,(r.source||'')+' · received '+stamp(r.receipt_us)+' · O '+r.open+' H '+r.high+' L '+r.low+' C '+r.close+' · volume '+(r.volume??'unavailable'));
    if(!result.revisions?.length)line(body,'No native provider revisions are stored for this candle.');
   }catch(e){if(!closed&&auditRequest===controller){body.replaceChildren();line(body,'Audit unavailable. Retry or select a smaller native interval.');}}finally{clearTimeout(timeout);position();}
  }
  async function refresh(){
   request?.abort();const s=read();map.replaceChildren();if(!s)return;
   if(!native.has(s.timeframe)){status.textContent='Coverage timelines use native intervals: 1m, 5m, 15m, 1h, 4h or 1d. Candle revision audit remains available below.';return;}
   let rows=bars().filter(c=>c.complete!==false),range=viewport?.();if(range)rows=rows.filter(c=>c.start_us/1e6>=range.from&&c.start_us/1e6<=range.to);rows=rows.slice(-600);
   if(!rows.length){status.textContent='No closed candles in this view.';return;}
   const controller=request=new AbortController(),timeout=setTimeout(()=>controller.abort(),10000);status.textContent='Checking saved candles, executions and depth…';
   try{const params=new URLSearchParams({instrument:s.instrument,timeframe:s.timeframe,start:rows[0].start_us,end:rows.at(-1).end_us,bins:48});const response=await fetch('/api/coverage-window?'+params,{signal:controller.signal});if(!response.ok)throw Error();const result=await response.json();if(closed||request!==controller)return;status.textContent=result.note;
    for(const [label,field] of [['Candles','candles'],['Executions','executions'],['Depth','depth_samples']]){const row=document.createElement('div');row.className='evidence-row';const name=document.createElement('span');name.textContent=label;row.append(name);const cells=document.createElement('div');cells.className='evidence-cells';for(const c of result.cells||[]){const b=document.createElement('button');b.type='button';b.className=(c[field]>0?'present':'missing')+(c.interruptions?' interrupted':'');b.title=stamp(c.start_us)+' · '+c[field]+' '+label.toLowerCase()+' · '+c.interruptions+' collector interruptions';b.setAttribute('aria-label',b.title);b.onclick=()=>{selected=rows.find(r=>r.start_us>=c.start_us&&r.start_us<c.end_us);audit();};cells.append(b);}row.append(cells);map.append(row);}
   }catch(e){if(!closed&&request===controller)status.textContent='Coverage check unavailable. Retry with fewer candles in view.';}finally{clearTimeout(timeout);position();}
  }
  menu.addEventListener('toggle',()=>{if(menu.open){refresh();position();}else{request?.abort();auditRequest?.abort();}});q('.evidence-refresh').onclick=refresh;q('.evidence-audit').onclick=audit;
  window.addEventListener('resize',position);document.addEventListener('scroll',position,true);
  return {inspect(c){if(c)selected=c;},audit(c){selected=c;menu.open=true;audit();},changed(){const s=read(),next=s?.instrument+'/'+s?.timeframe;if(next!==key){key=next;selected=null;request?.abort();auditRequest?.abort();body.replaceChildren();map.replaceChildren();if(menu.open)refresh();}},destroy(){closed=true;request?.abort();auditRequest?.abort();window.removeEventListener('resize',position);document.removeEventListener('scroll',position,true);menu.remove();}};
 }
 return {mount};
})();
