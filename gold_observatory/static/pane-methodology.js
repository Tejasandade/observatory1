"use strict";
// One A–B archive query and selection per pane. No main-chart DOM or state.
window.PaneMethodology=(()=>{
 const frames=['12M','6M','3M','1M','1w','1d','4h','3h','2h','1h','45m','30m','15m','10m','5m','3m','2m','1m'];
 function mount({container,read,bars,coordinate,price,update,config,store,drawLeg,save}){
  const root=document.createElement('details');root.className='pane-mtl';
  root.innerHTML='<summary>A–B MTL analyser</summary><label><input class="pane-mtl-visible" type="checkbox"> Show this chart’s MTL</label><label>Selected leg<select class="pane-mtl-leg"></select></label><div class="pane-mtl-actions"><button class="pane-mtl-draw" type="button">Draw A–B on chart</button><button class="pane-mtl-refresh" type="button">Refresh scan</button></div><details><summary>Leg settings</summary><div class="pane-mtl-frames"></div><label><input class="pane-mtl-outside" type="checkbox"> Include outside overlaps</label><label><input class="pane-mtl-extend" type="checkbox"> Extend boxes to visible edge</label><button class="pane-mtl-save" type="button">Save leg settings</button></details><label><input class="pane-mtl-origin" type="checkbox"> Origin / OB proxy</label><button class="pane-mtl-hide" type="button" hidden>Hide selected zone</button><button class="pane-mtl-restore" type="button">Restore hidden zones</button><p class="pane-mtl-status" role="status"></p><small class="pane-mtl-coverage"></small>';
  container.append(root);const q=s=>root.querySelector(s),selector=q('.pane-mtl-leg'),visible=q('.pane-mtl-visible'),origin=q('.pane-mtl-origin'),status=q('.pane-mtl-status');
  visible.checked=config().mtlVisible===true;origin.checked=config().mtlOrigin===true;
  for(const f of frames){const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.dataset.frame=f;label.append(input,document.createTextNode(f));q('.pane-mtl-frames').append(label);}
  let data=null,key='',selected=config().mtlLeg||'',zone=null,controller=null,generation=0,closed=false,loadedAt=0,busy=false,retryAt=0,signature='';
  const leg=()=>read()?.drawings?.find(d=>d.kind==='leg'&&d.id===selected&&!d.hidden);
  function cancel(){generation++;controller?.abort();controller=null;busy=false;}
  function fields(){const d=leg();if(!d)return;for(const input of q('.pane-mtl-frames').querySelectorAll('input'))input.checked=(d.mtl_frames||frames).includes(input.dataset.frame);q('.pane-mtl-outside').checked=!!d.mtl_outside;q('.pane-mtl-extend').checked=!!d.mtl_extend_boxes;}
  function note(){const s=read(),d=leg();status.textContent=s?.replay_context?'MTL archive scans pause in replay; current archive conclusions are not historical evidence.':!visible.checked?'MTL hidden':!d?'Draw or choose an A–B leg on this chart.':busy?'Reading selected leg from saved archives…':!data?'Waiting for the selected leg scan.':`${data.leg_label||d.label} · ${data.zones?.length||0} FVGs${data.provisional?' · B in future; C1 developing':''} · ${data.message||''}`;q('.pane-mtl-coverage').textContent=data?Object.entries(data.frame_coverage||{}).map(([f,n])=>`${f}: ${n} bars / ${data.frame_gaps?.[f]||0} gaps`).join(' · '):'';q('.pane-mtl-hide').hidden=!zone;}
  async function refresh(force=false){const s=read(),d=leg();if(closed||s?.replay_context||!visible.checked||!d||busy||!force&&(Date.now()<retryAt||data&&Date.now()-loadedAt<60000))return;
   const token=generation;busy=true;controller=new AbortController();const request=controller,timeout=setTimeout(()=>request.abort(),20000);note();
   try{const r=await fetch('/api/methodology?instrument='+encodeURIComponent(s.instrument)+'&leg_id='+encodeURIComponent(d.id),{signal:request.signal});if(!r.ok)throw Error('Selected leg scan unavailable');const value=await r.json();if(closed||token!==generation)return;if(value.leg_id!==d.id)throw Error('Leg scan did not match this chart');data=value;loadedAt=Date.now();note();update();}
   catch(e){if(token===generation&&!closed){data=null;retryAt=Date.now()+10000;status.textContent='MTL scan paused · '+e.message;update();}}
   finally{clearTimeout(timeout);if(token===generation){busy=false;if(data)note();}}
  }
  function changed(){const s=read(),next=s?.instrument+'/'+s?.timeframe+'/'+!!s?.replay_context,legs=(s?.drawings||[]).filter(d=>d.kind==='leg'&&!d.hidden);
   if(next!==key){cancel();key=next;retryAt=0;data=null;zone=null;signature='';}
   if(!legs.some(d=>d.id===selected))selected=legs[0]?.id||'';
   const options=legs.map(d=>d.id+'/'+d.label).join('|');if(selector.dataset.options!==options){selector.replaceChildren(new Option('Choose a saved leg',''),...legs.map(d=>new Option(d.label,d.id)));selector.dataset.options=options;}selector.value=selected;
   const d=leg(),sig=d?JSON.stringify([d.id,d.created_us,d.anchors,d.mtl_frames,d.mtl_hidden,d.mtl_outside,d.mtl_extend_boxes]):'';
   if(sig!==signature){cancel();signature=sig;data=null;zone=null;fields();}
   note();if(visible.checked&&!s?.replay_context)refresh();
  }
  selector.onchange=()=>{selected=selector.value;config().mtlLeg=selected;store();signature='';changed();update();};
  visible.onchange=()=>{config().mtlVisible=visible.checked;store();if(!visible.checked)cancel();changed();update();};origin.onchange=()=>{config().mtlOrigin=origin.checked;store();update();};
  q('.pane-mtl-draw').onclick=()=>{drawLeg();root.closest('.pane-display').open=false;};q('.pane-mtl-refresh').onclick=()=>refresh(true);
  async function write(next){const d=leg();if(!d||read()?.replay_context)return;try{await save({...d,...next},d.id);signature='';changed();}catch(e){status.textContent=e.message;}}
  q('.pane-mtl-save').onclick=()=>write({mtl_frames:[...q('.pane-mtl-frames').querySelectorAll('input')].filter(i=>i.checked).map(i=>i.dataset.frame),mtl_outside:q('.pane-mtl-outside').checked,mtl_extend_boxes:q('.pane-mtl-extend').checked});
  q('.pane-mtl-hide').onclick=()=>{if(zone)write({mtl_hidden:[...new Set([...(leg()?.mtl_hidden||[]),zone])].slice(-200)});};q('.pane-mtl-restore').onclick=()=>write({mtl_hidden:[]});
  function paint(ctx,w,h){if(!visible.checked||read()?.replay_context||!leg()||!data)return;const palette=ChartAppearance.palette();ctx.save();ctx.beginPath();ctx.rect(0,0,w,h);ctx.clip();let labels=[];
   const line=(x,y,right,color,dash=false)=>{if(!Number.isFinite(y))return;ctx.strokeStyle=color;ctx.setLineDash(dash?[4,3]:[]);ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(right,y);ctx.stroke();};
   for(const z of (data.zones||[]).slice(-80)){const x=coordinate(z.start_us),right=data.extend_boxes?w:coordinate(z.confirmed_us),end=data.extend_boxes?w:coordinate(data.line_end_us||bars().at(-1)?.start_us),top=price(z.upper),bottom=price(z.lower);if(![x,right,end,top,bottom].every(Number.isFinite)||Math.max(right,end)<0||x>w)continue;const col=palette[z.direction==='bullish'?'green':'red'];ctx.lineWidth=zone===z.id?2:1;ctx.setLineDash([]);ctx.fillStyle=col+'16';ctx.fillRect(x,top,right-x,Math.max(1,bottom-top));ctx.strokeStyle=col+'aa';ctx.strokeRect(x,top,right-x,Math.max(1,bottom-top));line(x,price(z.midpoint),right,col+'aa',true);
    if(!z.outside)for(const k of ['c1','c2'])line(x,price(z[k]),end,col,k==='c2');
    if(origin.checked){const hi=price(z.origin_high),lo=price(z.origin_low);if(Number.isFinite(hi)&&Number.isFinite(lo)){ctx.fillStyle=col+'10';ctx.fillRect(x,hi,right-x,lo-hi);line(x,hi,right,col,true);line(x,lo,right,col,true);}}
    let y=Math.max(18,Math.min(h-5,top-5));if(labels.some(v=>Math.abs(v-y)<14)&&zone!==z.id)continue;labels.push(y);ctx.font='10px Segoe UI,sans-serif';ctx.fillStyle=col;ctx.fillText(z.timeframe+' '+(z.outside?'OUT ':'')+'FVG'+(!z.outside?' · C1/C2':'')+(zone===z.id?' · selected':''),Math.max(5,Math.min(w-140,x+5)),y);
   }ctx.restore();
  }
  function hit(p){if(!visible.checked||read()?.replay_context||!data)return false;const found=[...(data.zones||[])].reverse().find(z=>{const x=coordinate(z.start_us),right=data.extend_boxes?Infinity:coordinate(z.confirmed_us),hi=price(z.upper),lo=price(z.lower);return [x,hi,lo].every(Number.isFinite)&&p.x>=x-5&&p.x<=right+5&&p.y>=hi-5&&p.y<=lo+5;});if(!found)return false;zone=found.id;note();root.open=true;root.closest('.pane-display').open=true;update();return true;}
  return {changed,paint,hit,restore(){selected=config().mtlLeg||"";visible.checked=config().mtlVisible===true;origin.checked=config().mtlOrigin===true;cancel();data=null;signature="";changed();},select(id){if(read()?.drawings?.some(d=>d.id===id&&d.kind==='leg')){selected=id;config().mtlLeg=id;config().mtlVisible=visible.checked=true;store();signature='';changed();}},reset(){cancel();data=null;zone=null;signature='';},destroy(){closed=true;cancel();root.remove();}};
 }
 return {mount};
})();
