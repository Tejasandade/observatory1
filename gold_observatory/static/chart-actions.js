"use strict";
// Chart-authored drafts. Only the explicit Save button writes a level/watch.
window.ChartActions=(()=>{
 let session=null,menu=null;
 const nativeFrames=['1m','5m','15m','1h','4h','1d'];
 const round=(price,tick=.01)=>Number((Math.round(price/tick)*tick).toFixed(8));
 function bounds(d){const p=d.anchors.map(a=>a.price);return {lower:Math.min(...p),upper:Math.max(...p)};}
 function validate(d){
  if(!Number.isFinite(d.lower)||d.lower<=0||!Number.isFinite(d.upper)||d.upper<d.lower)return 'Choose a valid price or zone on the chart.';
  if(d.mode==='entry'&&!(d.side==='long'?d.invalidation>0&&d.invalidation<d.lower&&d.target>d.upper:d.target>0&&d.target<d.lower&&d.invalidation>d.upper))return 'Choose a stop outside your zone and a target on the other side.';
  return '';
 }
 function payload(d,fields){
  const common={instrument:d.instrument,label:fields.label.trim()};
  if(!common.label)throw Error('Give this watch a name.');const error=validate(d);if(error)throw Error(error);
  if(d.mode==='alert')return {...common,price:fields.boundary==='lower'?d.lower:d.upper,basis:fields.basis,direction:fields.direction};
  if(d.mode==='level')return {...common,lower:d.lower,upper:d.upper,timeframe:d.timeframe,type:fields.type,direction:fields.direction,notes:''};
  return {...common,lower:d.lower,upper:d.upper,invalidation:d.invalidation,target:d.target,side:d.side,timeframe:fields.timeframe,horizon:fields.horizon,drawing_id:d.drawing_id||null,cost_allowance:fields.cost===''?null:Number(fields.cost),minimum_rr:Number(fields.minimum_rr),watch_hours:24,notes:''};
 }
 function point(source,e){
  const pane=source.chart.panes()[0],el=pane?.getHTMLElement();if(!el)return null;const r=el.getBoundingClientRect();
  const p={x:e.clientX-r.left-source.chart.priceScale('left').width(),y:e.clientY-r.top};
  return p.x>=0&&p.x<=source.chart.timeScale().width()&&p.y>=0&&p.y<=pane.getHeight()?p:null;
 }
 function source(options){
  const s={...options,update:()=>{},disposed:false};
  s.tick=()=>{const n=Number(s.read()?.product?.tick_size);return n>0?n:.01;};
  s.price=e=>{const p=point(s,e),v=p?s.series.coordinateToPrice(p.y):null;return v>0?round(v,s.tick()):null;};
  const primitive={attached:p=>s.update=p.requestUpdate,paneViews:()=>[{zOrder:()=> 'top',renderer:()=>({draw:t=>t.useMediaCoordinateSpace(c=>paint(s,c.context,c.mediaSize.width,c.mediaSize.height))})}]};s.series.attachPrimitive(primitive);
  const down=e=>{if(session?.source!==s||e.button!==0)return;const p=point(s,e);if(!p)return;
   if(session.pick){e.preventDefault();e.stopImmediatePropagation();session.pointer=e.pointerId;s.element.setPointerCapture(e.pointerId);return;}
   const keys=session.draft.mode==='entry'?['lower','upper','invalidation','target']:session.draft.mode==='level'?['lower','upper']:[session.form.elements.boundary?.value==='lower'?'lower':'upper'];
   const key=keys.find(k=>Number.isFinite(session.draft[k])&&Math.abs(s.series.priceToCoordinate(session.draft[k])-p.y)<9);
   if(key){e.preventDefault();e.stopImmediatePropagation();session.drag=key;session.pointer=e.pointerId;s.element.setPointerCapture(e.pointerId);s.chart.applyOptions({handleScroll:false,handleScale:false});}
  };
  const move=e=>{if(session?.source!==s)return;const price=s.price(e);if(price==null)return;
   if(session.pick){session.hover=price;s.update();}else if(session.drag){e.preventDefault();e.stopImmediatePropagation();const d=session.draft,k=session.drag;
    if(k==='lower'||k==='upper'){if(d.lower===d.upper){d.lower=price;d.upper=price;}else d[k]=k==='lower'?Math.min(price,d.upper):Math.max(price,d.lower);}else d[k]=price;render();}
  };
  const up=e=>{if(session?.source!==s||session.pointer!==e.pointerId)return;e.preventDefault();e.stopImmediatePropagation();
   const price=s.price(e),pick=session.pick;session.pointer=null;session.drag=null;if(s.element.hasPointerCapture(e.pointerId))s.element.releasePointerCapture(e.pointerId);
   if(pick&&price!=null){const d=session.draft;if(pick==='zone-start'){d.lower=price;d.upper=price;session.pick='zone-end';}
    else if(pick==='zone-end'){d.lower=Math.min(d.lower,price);d.upper=Math.max(d.upper,price);session.pick=null;}
    else if(pick==='price'){d.lower=d.upper=price;session.pick=null;}
    else {d[pick]=price;session.pick=null;}}
   s.chart.applyOptions({handleScroll:!session.pick,handleScale:!session.pick});render();
  };
  const cancel=()=>{if(session?.source!==s)return;const pointer=session.pointer;session.pointer=null;session.drag=null;if(pointer!=null&&s.element.hasPointerCapture(pointer))s.element.releasePointerCapture(pointer);s.chart.applyOptions({handleScroll:!session.pick,handleScale:!session.pick});};
  for(const [event,fn] of [['pointerdown',down],['pointermove',move],['pointerup',up],['pointercancel',cancel]])s.element.addEventListener(event,fn,true);
  s.destroy=()=>{if(session?.source===s)close();if(menu?.source===s)closeMenu();s.disposed=true;for(const [event,fn] of [['pointerdown',down],['pointermove',move],['pointerup',up],['pointercancel',cancel]])s.element.removeEventListener(event,fn,true);s.series.detachPrimitive(primitive);};
  s.changed=()=>{if(session?.source===s){const v=s.read();if(!v||v.instrument!==session.draft.instrument||v.timeframe!==session.draft.timeframe||s.enabled?.()===false)close();}s.update();};
  return s;
 }
 function closeMenu(){if(!menu)return;menu.unregister();menu.element.remove();menu=null;}
 function context(s,e,d,price){
  if(s.enabled?.()===false)return;closeMenu();const el=document.createElement('div');el.className='chart-action-menu';el.setAttribute('role','menu');
  const selected=d&&['horizontal','rectangle','position'].includes(d.kind)?d:null;
  for(const [mode,label] of [['alert','Set alert here'],['level','Add client level'],['entry','Plan entry watch']]){const b=document.createElement('button');b.type='button';b.setAttribute('role','menuitem');b.textContent=label;b.onclick=()=>{closeMenu();open(mode,s,selected,price);};el.append(b);}
  document.body.append(el);el.style.left=Math.max(8,Math.min(e.clientX,innerWidth-el.offsetWidth-8))+'px';el.style.top=Math.max(8,Math.min(e.clientY,innerHeight-el.offsetHeight-8))+'px';
  const unregister=ChartPopovers.register({element:el,visible:()=>el.isConnected,close:closeMenu});menu={source:s,element:el,unregister};el.querySelector('button').focus();
 }
 function close(){if(!session)return;const old=session;session=null;old.risk?.destroy();old.unregister();old.element.remove();if(old.pointer!=null&&old.source.element.hasPointerCapture(old.pointer))old.source.element.releasePointerCapture(old.pointer);old.source.chart.applyOptions({handleScroll:true,handleScale:true});old.source.update();}
 function open(mode,s,d=null,price=null){
  if(!s||s.disposed||s.enabled?.()===false||!s.read())return;close();closeMenu();s.activate?.();
  window.ChartFocus=s.element;
  const v=s.read(),zone=d?bounds(d):price>0?{lower:round(price,s.tick()),upper:round(price,s.tick())}:{lower:null,upper:null};
  const draft={mode,instrument:v.instrument,timeframe:v.timeframe,drawing_id:d?.id,side:'long',...zone};
  if(d?.kind==='position'&&mode!=='entry'){draft.lower=draft.upper=d.anchors[0].price;}
  if(d?.kind==='position'&&mode==='entry'){draft.lower=draft.upper=d.anchors[0].price;draft.invalidation=d.anchors[1].price;draft.target=d.target_price??d.anchors[0].price+(d.anchors[0].price-d.anchors[1].price)*(d.reward_multiple||2);draft.side=d.position_side==='short'?'short':'long';}
  const el=document.createElement('aside');el.className='chart-action-ticket';el.setAttribute('role','dialog');el.setAttribute('aria-label',{alert:'Chart price alert',level:'Chart client level',entry:'Chart entry watch'}[mode]);
  el.innerHTML=`<header><strong>${{alert:'Price alert',level:'Client level',entry:'Entry watch'}[mode]}</strong><button type="button" class="action-close" aria-label="Close draft">×</button></header><small class="action-market"></small><form><label>Name<input name="label" maxlength="80" required></label><div class="action-price-summary"></div><div class="action-picks"><button type="button" data-pick="price">Pick price</button><button type="button" data-pick="zone-start">Pick zone</button></div><div class="action-options"></div><p class="action-hint" role="status"></p><button type="submit" class="primary action-save">${mode==='alert'?'Arm alert':mode==='level'?'Save client level':'Save entry watch'}</button><small class="action-semantics"></small></form>`;
  document.body.append(el);const form=el.querySelector('form'),opts=el.querySelector('.action-options');
  form.elements.label.value=d?.label||{alert:'Price watch',level:'Client level',entry:'Client entry watch'}[mode];el.querySelector('.action-market').textContent=(v.metadata?.symbol||v.instrument)+' · '+v.timeframe;
  if(mode==='alert'){opts.innerHTML='<label>Watch boundary<select name="boundary"><option value="upper">Upper / line price</option><option value="lower">Lower boundary</option></select></label><label>Quote<select name="basis"><option value="bid">Bid</option><option value="ask">Ask</option><option value="mid">Midpoint</option></select></label><label>Crossing<select name="direction"><option value="either">Either direction</option><option value="up">Upward</option><option value="down">Downward</option></select></label>';el.querySelector('.action-semantics').textContent='Arms from now. A fresh quote establishes the starting side; a later crossing fires once. Delivery uses your existing notification settings.';}
  else if(mode==='level'){opts.innerHTML='<label>Type<select name="type"><option value="custom">Custom</option><option>FVG</option><option value="order_block">Order block</option><option>C1</option><option>C2</option><option value="swing">Swing</option></select></label><label>Direction<select name="direction"><option value="neutral">Neutral</option><option value="bullish">Bullish</option><option value="bearish">Bearish</option></select></label>';el.querySelector('.action-semantics').textContent='A saved context level. Choose Set alert separately to arm a price watch.';}
  else {opts.innerHTML='<div class="action-side"><button type="button" data-side="long">Long</button><button type="button" data-side="short">Short</button></div><div class="action-picks"><button type="button" data-pick="invalidation">Pick stop</button><button type="button" data-pick="target">Pick target</button></div><label>Confirmation<select name="timeframe">'+nativeFrames.map(f=>'<option>'+f+'</option>').join('')+'</select></label><label>Horizon<select name="horizon"><option value="scalp">Scalp</option><option value="intraday" selected>Intraday</option><option value="swing">Swing</option></select></label><details><summary>Risk & costs</summary><label>Minimum net R<select name="minimum_rr"><option>1.5</option><option selected>2</option><option>3</option></select></label><label>Round-trip cost · price units<input name="cost" type="number" min="0" step="any" placeholder="Not configured"></label></details>';form.elements.timeframe.value=nativeFrames.includes(v.timeframe)?v.timeframe:'5m';el.querySelector('.action-semantics').textContent='Choose your own stop and target on the chart. A saved watch tests future closed candles; it sends no order. Missing costs block entry admission.';}
  const unregister=ChartPopovers.register({element:el,visible:()=>el.isConnected,triggers:()=>s.triggers?.()||[],owners:()=>[s.element],close});
  session={draft,source:s,element:el,form,unregister,pick:zone.lower==null?'price':null,drag:null,pointer:null,saving:false};
  if(mode==='entry')session.risk=window.ChartRiskCard?.mount(form,()=>draft);
  el.querySelector('.action-close').onclick=close;
  el.addEventListener('click',e=>{const pick=e.target.closest('[data-pick]')?.dataset.pick,side=e.target.closest('[data-side]')?.dataset.side;if(session?.element!==el||session.saving)return;if(pick){session.pick=pick;s.activate?.();s.chart.applyOptions({handleScroll:false,handleScale:false});}if(side)draft.side=side;render();});
  form.onchange=render;
  form.onsubmit=async e=>{e.preventDefault();const current=session;if(!current||current.saving||current.saved)return;try{const error=validate(draft);if(error)throw Error(error);const body=payload(draft,Object.fromEntries(new FormData(form)));current.saving=true;render();
    const endpoint={alert:'/api/chart-alerts',level:'/api/levels',entry:'/api/theses'}[mode],r=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}),reply=await r.json();if(!r.ok)throw Error(typeof reply.detail==='string'?reply.detail:r.status===403?'Your account is read only.':'Could not save. Check the selected geometry.');
    await s.refresh?.();window.dispatchEvent(new CustomEvent('chart-records-change',{detail:{instrument:draft.instrument,mode,source:s}}));if(session===current){current.saved=true;current.element.querySelector('.action-hint').textContent=mode==='alert'?'Alert armed. Waiting for a fresh starting quote.':mode==='level'?'Client level saved.':'Entry watch saved from now.';current.element.querySelector('.action-save').disabled=true;current.element.querySelector('.action-save').textContent='Saved ✓';}
   }catch(error){if(session===current){current.saving=false;render();el.querySelector('.action-hint').textContent=error.message;}}};
  if(session.pick)s.chart.applyOptions({handleScroll:false,handleScale:false});render();
 }
 function render(){if(!session)return;const {draft:d,element:el,form,pick,saving}=session;session.saved=false;
  const fmt=p=>Number.isFinite(p)?p.toLocaleString('en-US',{maximumFractionDigits:8}):'Choose on chart';el.querySelector('.action-price-summary').textContent=d.lower===d.upper?'Price '+fmt(d.lower):'Zone '+fmt(d.lower)+' – '+fmt(d.upper);
  if(d.mode==='entry')el.querySelector('.action-price-summary').textContent+=' · Stop '+fmt(d.invalidation)+' · Target '+fmt(d.target);
  session.risk?.changed();
  el.querySelector('.action-hint').textContent=saving?'Saving…':pick?{price:'Click your price on this chart.','zone-start':'Click the first zone boundary.','zone-end':'Click the other zone boundary.',invalidation:'Click your hard invalidation price.',target:'Click your target price.'}[pick]:validate(d)||'Drag a draft line to adjust its price, then save.';
  for(const b of el.querySelectorAll('[data-side]'))b.setAttribute('aria-pressed',String(b.dataset.side===d.side));
  const save=el.querySelector('.action-save');save.disabled=saving||!!pick||!!validate(d);save.textContent=saving?'Saving…':d.mode==='alert'?'Arm alert':d.mode==='level'?'Save client level':'Save entry watch';session.source.update();
 }
 function paint(s,ctx,w,h){if(session?.source!==s)return;const {draft:d,pick,hover}=session,c=ChartAppearance.palette();ctx.save();ctx.beginPath();ctx.rect(0,0,w,h);ctx.clip();
  const rows=d.mode==='entry'?[['Zone',d.lower,c.gold],['Zone upper',d.upper,c.gold],['Stop',d.invalidation,c.red],['Target',d.target,c.green]]:d.mode==='alert'?[['Alert',session.form.elements.boundary.value==='lower'?d.lower:d.upper,c.gold]]:[['Level',d.lower,c.gold],['Zone upper',d.upper,c.gold]];
  if(pick&&hover!=null)rows.push(['Choose here',hover,c.blue]);for(const [name,v,color] of rows){if(!Number.isFinite(v))continue;const y=s.series.priceToCoordinate(v);if(y==null)continue;ctx.strokeStyle=color;ctx.lineWidth=1;ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle=color;ctx.font='11px Segoe UI';ctx.fillText(name+' · '+v.toLocaleString('en-US',{maximumFractionDigits:8}),12,y-6);ctx.fillRect(w-24,y-4,8,8);}ctx.restore();
 }
 return {source,open,context,close,owns:s=>session?.source===s,geometry:{round,bounds,validate,payload,point}};
})();
