"use strict";
(function(root){
 const finite=Number.isFinite;
 function nearest(run,x,coordinate){return run?.points?.reduce((best,p)=>{const px=coordinate(p.end_us??p.start_us);return finite(px)&&(!best||Math.abs(px-x)<best.distance)?{point:p,distance:Math.abs(px-x)}:best;},null)?.point||null;}
 function levels(state){const out=[];for(const l of state?.levels||[]){for(const [edge,value] of [['low',l.lower],['high',l.upper]])if(finite(value)&&!out.some(p=>p.price===value&&p.id===l.id))out.push({id:l.id,price:value,label:l.label+(l.lower===l.upper?'':' · '+edge)});}for(const d of state?.drawings||[]){if(d.hidden||!['horizontal','rectangle'].includes(d.kind))continue;for(const a of d.anchors||[]){if(finite(a.price)&&!out.some(p=>p.price===a.price&&p.id===d.id))out.push({id:d.id,price:a.price,label:d.label||d.kind});}}return out;}
 function nextClose(ctx,w,h,run,hooks,palette){
  const p=run.points?.find(p=>p.step===run.first_unopened_step);if(!p)return;
  const a=hooks.coordinate(p.start_us),b=hooks.coordinate(p.end_us),lo=hooks.price(p.lower),hi=hooks.price(p.upper),mid=hooks.price(p.close);
  if(![a,b,lo,hi,mid].every(finite)||p.lower<=0||p.lower>p.close||p.close>p.upper||b<0||a>w)return;
  const left=Math.max(0,Math.min(a,b)),right=Math.min(w,Math.max(a,b)),end=Math.max(0,Math.min(w-1,b));
  ctx.save();ctx.beginPath();ctx.rect(0,32,w,h-32);ctx.clip();
  ctx.fillStyle=palette.blue+'19';ctx.fillRect(left,hi,Math.max(2,right-left),Math.max(1,lo-hi));
  ctx.strokeStyle=palette.blue+'77';ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(left,hi);ctx.lineTo(right,hi);ctx.moveTo(left,lo);ctx.lineTo(right,lo);ctx.stroke();ctx.setLineDash([]);
  ctx.lineWidth=2;ctx.strokeStyle=palette.blue;ctx.beginPath();ctx.moveTo(end,hi);ctx.lineTo(end,lo);ctx.moveTo(end-5,hi);ctx.lineTo(end+5,hi);ctx.moveTo(end-5,lo);ctx.lineTo(end+5,lo);ctx.stroke();
  ctx.strokeStyle=palette.gold;ctx.beginPath();ctx.moveTo(left,mid);ctx.lineTo(right,mid);ctx.stroke();ctx.fillStyle=palette.gold;ctx.beginPath();ctx.arc(end,mid,3,0,Math.PI*2);ctx.fill();
  ctx.fillStyle=palette.blue;ctx.font='11px Segoe UI, sans-serif';const label='Next '+run.timeframe+' close range';
  const lx=Math.max(8,Math.min(w-195,left+6)),ly=Math.max(51,Math.min(h-35,hi-22));ctx.fillText(label,lx,ly);
  ctx.font='10px Segoe UI, sans-serif';ctx.fillStyle=palette.gold;
  const stamp=globalThis.ChartClock?.format?.(p.end_us)||new Date(p.end_us/1000).toISOString();
  ctx.fillText('Closes '+stamp,lx,ly+14);ctx.restore();
 }
 function paint(ctx,w,h,run,hooks,{palette,review=false,now=Date.now()*1000,scenario='all',ghosts=false,nextOnly=false,fixed=false,observations=[]}={}){
  if(nextOnly&&!review){nextClose(ctx,w,h,run,hooks,palette);return;}
  const points=run.points.filter(p=>(fixed||review||p.end_us>now)&&[hooks.coordinate(p.start_us),hooks.price(p.lower),hooks.price(p.upper)].every(finite));if(!points.length)return;
  const origin=hooks.coordinate(run.as_of_us??run.origin_end_us),anchor=hooks.price(run.mark??run.reference_close);if(!finite(origin)||!finite(anchor))return;
  // A forecast close belongs at the interval END. Candle outlines retain their
  // usual opening-time coordinate; they must not shift the closing-price path.
  const spacing=points.length>1?Math.abs(hooks.coordinate(points[1].start_us)-hooks.coordinate(points[0].start_us)):20,x=p=>hooks.coordinate(p.end_us);
  ctx.save();ctx.beginPath();ctx.rect(0,32,w,h-32);ctx.clip();ctx.fillStyle=palette.blue+'05';ctx.fillRect(Math.max(0,origin),32,Math.max(0,w-origin),h-32);
  ctx.strokeStyle=palette.blue+'70';ctx.setLineDash([2,5]);ctx.beginPath();ctx.moveTo(origin,32);ctx.lineTo(origin,h);ctx.stroke();ctx.setLineDash([]);
  function band(lo,hi,alpha){const usable=points.filter(p=>finite(p[lo])&&finite(p[hi]));if(!usable.length)return;ctx.beginPath();ctx.moveTo(origin,anchor);for(const p of usable)ctx.lineTo(x(p),hooks.price(p[hi]));for(const p of [...usable].reverse())ctx.lineTo(x(p),hooks.price(p[lo]));ctx.closePath();ctx.fillStyle=palette.blue+alpha;ctx.fill();}
  band('lower','upper','16');band('inner_lower','inner_upper','22');
  ctx.strokeStyle=palette.gold+'c0';ctx.lineWidth=1.3;ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(origin,anchor);for(const p of points)ctx.lineTo(x(p),hooks.price(p.close));ctx.stroke();ctx.setLineDash([]);
  const paths=(run.scenarios||[]).filter(s=>scenario==='all'||s.id===scenario),colors={up:palette.green,flat:palette.gold,down:palette.red};
  for(const path of paths){const visible=path.points.filter(p=>review||p.end_us>now);if(!visible.length)continue;ctx.strokeStyle=colors[path.id]||palette.blue;ctx.lineWidth=scenario==='all'?1.7:2.3;ctx.globalAlpha=scenario==='all'?.75:1;ctx.beginPath();ctx.moveTo(origin,anchor);for(const p of visible)ctx.lineTo(x(p),hooks.price(p.close));ctx.stroke();
   const end=visible.at(-1),ex=x(end),ey=hooks.price(end.close);if(ex>=0&&ex<w){ctx.fillStyle=colors[path.id]||palette.blue;ctx.font='10px Segoe UI, sans-serif';ctx.fillText('End '+path.id+' '+(path.share*100).toFixed(0)+'%',Math.min(w-92,ex+6),Math.max(48,Math.min(h-14,ey)));}
  }
  ctx.globalAlpha=1;
  if(ghosts){const example=paths.find(p=>p.id===scenario)||[...paths].sort((a,b)=>b.share-a.share)[0];for(const p of example?.points||[]){if(p.start_us<run.issued_us||!review&&p.start_us<now)continue;const px=hooks.coordinate(p.start_us),o=hooks.price(p.open),c=hooks.price(p.close),hi=hooks.price(p.high),lo=hooks.price(p.low);if(![px,o,c,hi,lo].every(finite)||px<0||px>w)continue;ctx.strokeStyle=(p.close>=p.open?palette.green:palette.red)+'99';const width=Math.max(3,Math.min(18,spacing*.38));ctx.beginPath();ctx.moveTo(px,hi);ctx.lineTo(px,lo);ctx.stroke();ctx.strokeRect(px-width/2,Math.min(o,c),width,Math.max(1,Math.abs(o-c)));}}
  if(fixed){for(const o of observations){const p=points.find(p=>p.step===o.step&&p.end_us===o.end_us);if(!p||o.end_us>now||!finite(o.close))continue;const px=x(p),py=hooks.price(o.close);if(!finite(py)||px<0||px>w)continue;ctx.strokeStyle=o.inside?palette.blue:palette.red;ctx.lineWidth=1;ctx.setLineDash([2,3]);ctx.beginPath();ctx.moveTo(px,hooks.price(p.close));ctx.lineTo(px,py);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.arc(px,py,3,0,Math.PI*2);ctx.fill();}}
  const first=points.find(p=>p.unopened_at_issue&&x(p)>=0&&x(p)<w);if(first){ctx.fillStyle=palette.blue;ctx.font='11px Segoe UI, sans-serif';const issued=globalThis.ChartClock?.format?.(run.issued_us)||new Date(run.issued_us/1000).toISOString();ctx.fillText(fixed?'Held window · issued '+issued:review?'Issued forecast · frozen':scenario==='none'?'Estimated close range · research':run.target_kind==='literal_candle_colour_and_joint_path'?'Minute-conditioned scenarios · experimental':'Scenario paths · unvalidated',Math.max(8,Math.min(w-265,x(first)+8)),Math.max(52,Math.min(h-16,hooks.price(first.upper)-13)));}
  ctx.restore();
 }
 const api={paint,nextClose,nearest,levels};root.ForecastLens=api;if(typeof module==='object')module.exports=api;
})(typeof window==='object'?window:globalThis);
