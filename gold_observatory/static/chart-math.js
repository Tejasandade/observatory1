"use strict";
window.ChartMath = (()=>{
  function ema(candles,length){if(!Number.isInteger(length)||length<1||length>500)throw Error('EMA period must be an integer from 1 to 500');let seed=[],value=null,previous=null;return candles.map(c=>{if(previous!=null&&previous!==c.start_us){seed=[];value=null;}previous=c.end_us;if(value==null){seed.push(c.close);if(seed.length===length)value=seed.reduce((a,b)=>a+b,0)/length;}else value=c.close*2/(length+1)+value*(1-2/(length+1));return value==null?{time:c.start_us/1e6}:{time:c.start_us/1e6,value};});}
  function fib(a,b,ratios){return ratios.map(r=>({ratio:r,price:b.price+(a.price-b.price)*r}));}
  function segmentDistance(p,a,b){const dx=b.x-a.x,dy=b.y-a.y,t=Math.max(0,Math.min(1,((p.x-a.x)*dx+(p.y-a.y)*dy)/(dx*dx+dy*dy||1)));return Math.hypot(p.x-a.x-t*dx,p.y-a.y-t*dy);}
  function merge(saved,live,cap=10000){const candles=new Map(),features=new Map(),oi=new Map();for(const source of [saved,live]){(source.candles||[]).forEach(c=>candles.set(c.start_us,c));(source.features||[]).forEach(f=>{if(f)features.set(f.bar_start_us,f);});(source.open_interest||[]).forEach(x=>oi.set(x.start_us,x));}const rows=[...candles.values()].sort((a,b)=>a.start_us-b.start_us).slice(-cap),times=new Set(rows.map(c=>c.start_us));return {candles:rows,features:rows.map(c=>features.get(c.start_us)),open_interest:[...oi.values()].filter(x=>times.has(x.start_us)).sort((a,b)=>a.start_us-b.start_us)};}
  function position(entry,stop,multiple,target=null,side='auto'){target=target??entry+(entry-stop)*multiple;const risk=Math.abs(entry-stop),direction=side==='auto'?(entry>stop?'long':'short'):side;return {entry,stop,target,risk,direction,multiple:Math.abs(target-entry)/risk,valid:[entry,stop,target].every(Number.isFinite)&&target>0&&(direction==='long'?stop<entry&&entry<target:target<entry&&entry<stop)};}
  function measurement(a,b,candles,pipSize=.1,tickSize=null){const change=b.price-a.price;return {change,pips:Number.isFinite(pipSize)&&pipSize>0?change/pipSize:null,ticks:Number.isFinite(tickSize)&&tickSize>0?change/tickSize:null,percent:(b.price/a.price-1)*100,seconds:Math.abs(b.time_us-a.time_us)/1e6,bars:candles.filter(c=>c.start_us>=Math.min(a.time_us,b.time_us)&&c.start_us<=Math.max(a.time_us,b.time_us)).length};}
  function mergeFlow(saved,live,cap=10000){if(!saved)return live;if(!live)return saved;const bars=new Map([...saved.bars,...live.bars].map(b=>[b.start_us,b]));return {...live,bars:[...bars.values()].sort((a,b)=>a.start_us-b.start_us).slice(-cap),gaps:[...(saved.gaps||[]),...(live.gaps||[])].filter((g,i,a)=>a.findIndex(x=>x.received_us===g.received_us&&x.reason===g.reason)===i)};}
  // Load the live tail first; alternate bounded history pages with live updates.
  // A failed page shrinks instead of retrying the same oversized seed forever.
  function flowLoader(){
    let key='',edge=0,count=0,done=false,history=false,size=4;
    return {async read(market,frame,details,signal){
      const next=market+'|'+frame+'|'+details;
      if(key!==next){key=next;edge=count=0;done=history=false;size=/[dwM]$/.test(frame)?1:4;}
      const page=history&&!done&&edge>0,limit=size,stamp=key;
      const url='/api/order-flow?instrument='+encodeURIComponent(market)+'&timeframe='+encodeURIComponent(frame)+'&limit='+limit+'&details='+details+(page?'&before='+edge:'');
      try{
        const r=await fetch(url,{signal});if(!r.ok)throw Error('Trade history unavailable');
        const body=await r.json();if(stamp!==key)return null;
        const bars=body.bars||[];
        if(bars.length){const oldest=Math.min(...bars.map(b=>b.start_us));if(!edge||oldest<edge){edge=oldest;count+=bars.length;}}
        if(page&&(bars.length<limit||count>=120))done=true;
        history=!page&&!done;return body;
      }catch(e){if(stamp===key)size=Math.max(1,Math.floor(size/2));throw e;}
    }};
  }
  return {ema,merge,mergeFlow,position,measurement,fib,segmentDistance,flowLoader};
})();
