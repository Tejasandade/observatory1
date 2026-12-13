"use strict";
// OHLC scenarios only. Unknown paths never contribute a numerical return.
window.ReplayMath=(()=>{
 const holds={'1m':20,'5m':12,'15m':16,'1h':12,'4h':12,'1d':10};
 function enter(side,bar,stop,target,settings){
  const d=side==='long'?1:-1,s=settings.spread,entry=bar.open+(bar.price_basis==='broker_bid'?(d===1?s:0):d*s/2)+d*settings.slippage,risk=d*(entry-stop);
  if(!Number.isFinite(entry+stop+target)||risk<=0||d*(target-entry)<=0)throw Error('Stop or target is behind the next-open entry.');
  return {id:'manual-'+bar.start_us,side,timeframe:settings.timeframe,family:'manual',entry,entry_us:bar.start_us,plan:{stop,target},risk,outcome:'open',held:0,last_end_us:bar.start_us,net_r:null};
 }
 function advance(t,b,s,close=false){
  if(t.outcome!=='open')return t;
  if(t.last_end_us!==b.start_us){Object.assign(t,{outcome:'unknown_gap',net_r:null,exit_us:b.start_us});return t;}
  const d=t.side==='long'?1:-1,offset=b.price_basis==='broker_bid'?(d===1?0:s.spread):-d*s.spread/2;
  const low=b.low+offset,high=b.high+offset,open=b.open+offset,stop=t.plan.stop,target=t.plan.target;
  t.held++;t.last_end_us=b.end_us;
  let outcome,price;
  if(d===1?open<=stop:open>=stop){outcome='stop';price=open;}
  else if(d===1?open>=target:open<=target){outcome='target';price=target;}
  else if(low<=Math.min(stop,target)&&high>=Math.max(stop,target)){Object.assign(t,{outcome:'ambiguous',ambiguous:true,net_r:null,exit_us:b.end_us});return t;}
  else if(d===1?low<=stop:high>=stop){outcome='stop';price=stop;}
  else if(d===1?high>=target:low<=target){outcome='target';price=target;}
  else if(close||t.family!=='manual'&&t.held>=holds[t.timeframe]){outcome='time_exit';price=b.close+offset;}
  else return t;
  price-=d*s.slippage;const move=d*(price-t.entry),den=t.risk+s.costs;
  Object.assign(t,{outcome,exit:price,exit_us:b.end_us,gross_r:move/t.risk,net_r:(move-s.costs)/den,cost_r:s.costs/den});return t;
 }
 function summary(trades){let equity=0,peak=0,drawdown=0;const done=trades.filter(t=>Number.isFinite(t.net_r)&&!t.ambiguous).sort((a,b)=>a.exit_us-b.exit_us);for(const t of done){equity+=t.net_r;peak=Math.max(peak,equity);drawdown=Math.max(drawdown,peak-equity);}return {resolved:done.length,win_rate:done.length?done.filter(t=>t.net_r>0).length/done.length:null,mean_net_r:done.length?equity/done.length:null,sum_net_r:equity,max_drawdown_r:drawdown,unknown:trades.filter(t=>t.outcome==='unknown_gap').length,ambiguous:trades.filter(t=>t.ambiguous).length,open:trades.filter(t=>t.outcome==='open').length};}
 function visibleTrades(trades,cutoff){return trades.filter(t=>t.entry_us<cutoff).map(t=>{
  // Project entry facts first. Future exit fields (including held bars and R) must
  // not leak through a hidden outcome into an export or the results table.
  const known={};for(const k of ['id','side','timeframe','family','horizon','plan','signal_us','entry','entry_us','risk','costs'])if(k in t)known[k]=t[k];
  if(t.exit_us!=null&&t.exit_us<=cutoff){for(const k of ['outcome','exit','exit_us','net_r','gross_r','cost_r','ambiguous'])if(k in t)known[k]=t[k];}
  else Object.assign(known,{outcome:'open',net_r:null,ambiguous:false});
  return known;
 });}
 function draft(side,bars,tick){
  const b=bars.at(-1),d=side==='long'?1:-1,known=bars.slice(-14),range=known.reduce((sum,c)=>sum+c.high-c.low,0)/Math.max(1,known.length),risk=Math.max(range,tick*10),snap=v=>Number((Math.round(v/tick)*tick).toFixed(8));
  return {side,type:'market',entry:snap(b.close),stop:snap(Math.max(tick,b.close-d*risk)),target:snap(Math.max(tick,b.close+d*risk*2))};
 }
 function validOrder(o){const d=o.side==='long'?1:-1;return [o.entry,o.stop,o.target].every(v=>Number.isFinite(v)&&v>0)&&d*(o.entry-o.stop)>0&&d*(o.target-o.entry)>0;}
 function fillOrder(o,b,s){
  if(!validOrder(o))throw Error('Place the stop and target on opposite sides of entry.');
  if(o.type!=='limit')return {trade:enter(o.side,b,o.stop,o.target,s),intrabar:false};
  const d=o.side==='long'?1:-1,offset=b.price_basis==='broker_bid'?(d===1?s.spread:0):d*s.spread/2,open=b.open+offset;
  const atOpen=d===1?open<=o.entry:open>=o.entry,touched=d===1?b.low+offset<=o.entry:b.high+offset>=o.entry;
  if(!touched)return null;
  const raw=atOpen?open:o.entry,entry=d===1?Math.min(o.entry,raw+s.slippage):Math.max(o.entry,raw-s.slippage);
  // A limit fill may improve at the open, but cannot exceed its limit price.
  const trade=enter(o.side,{...b,open:entry-offset},o.stop,o.target,{...s,slippage:0});
  // An OHLC limit touch does not establish the sequence of the later extremes.
  return {trade,intrabar:!atOpen};
 }
 function advanceFill(fill,b,s){
  const t=fill.trade;
  if(fill.intrabar){const d=t.side==='long'?1:-1,offset=b.price_basis==='broker_bid'?(d===1?0:s.spread):-d*s.spread/2,lo=b.low+offset,hi=b.high+offset;
   if(lo<=Math.min(t.plan.stop,t.plan.target)||hi>=Math.max(t.plan.stop,t.plan.target)){Object.assign(t,{outcome:'ambiguous',ambiguous:true,net_r:null,exit_us:b.end_us,last_end_us:b.end_us});return t;}}
  return advance(t,b,s);
 }
 return {enter,advance,summary,visibleTrades,draft,validOrder,fillOrder,advanceFill};
})();
