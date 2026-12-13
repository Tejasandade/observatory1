"use strict";
// Links share UTC time or a symbol, never a pointer price across markets.
window.ChartLinks=(()=>{
 const members=new Set();let flags={symbol:false,time:false,navigation:false},busy=false;
 function configure(value){flags={symbol:value?.symbol===true,time:value?.time===true,navigation:value?.navigation===true};if(!flags.time)for(const m of members)m.cursor.hidden=true;}
 function attach({panel,element,chart,bars}){
  const cursor=document.createElement('div');cursor.className='chart-linked-cursor';cursor.hidden=true;element.append(cursor);
  const member={panel,element,chart,bars,cursor};members.add(member);
  const allowed=m=>m.panel.__workspaceVisible!==false;
  const cross=p=>{if(!flags.time||busy)return;for(const m of members){if(m===member||!allowed(m))continue;const list=m.bars(),last=list.at(-1);let x=null;if(typeof p.time==='number'&&last&&p.time*1e6<=last.end_us&&p.time*1e6>=list[0].start_us){const candle=list.findLast(b=>b.start_us<=p.time*1e6&&b.end_us>p.time*1e6);if(candle)x=m.chart.timeScale().timeToCoordinate(candle.start_us/1e6);}m.cursor.hidden=x==null;if(x!=null)m.cursor.style.left=x+'px';}};
  const navigate=r=>{if(!flags.navigation||busy||!r||!allowed(member))return;busy=true;try{for(const m of members){if(m===member||!allowed(m))continue;const list=m.bars();if(!list.length)continue;const from=Math.max(r.from,list[0].start_us/1e6),to=Math.min(r.to,list.at(-1).end_us/1e6);if(from<to)try{m.chart.timeScale().setVisibleRange({from,to});}catch{}}}finally{busy=false;}};
  chart.subscribeCrosshairMove(cross);chart.timeScale().subscribeVisibleTimeRangeChange?.(navigate);
  return ()=>{members.delete(member);cursor.remove();chart.unsubscribeCrosshairMove?.(cross);chart.timeScale().unsubscribeVisibleTimeRangeChange?.(navigate);};
 }
 document.addEventListener('change',e=>{if(!flags.symbol||busy||!e.target.matches?.('#instrument,.pane-market'))return;const source=e.target,value=source.value;busy=true;try{for(const input of document.querySelectorAll('#instrument,.pane-market'))if(input!==source&&!input.disabled&&[...input.options].some(o=>o.value===value)){input.value=value;input.dispatchEvent(new Event('change',{bubbles:true}));}}finally{busy=false;}});
 return {attach,configure,settings:()=>({...flags})};
})();
