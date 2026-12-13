"use strict";
window.ChartLive = (() => {
  function bars(closed, live, previous=[]) {
    const result=closed.filter(c=>c.complete!==false||c.chart_preview).map(c=>({...c})),f=live?.forming;
    const base=live?.chart_base_forming,preview=result.at(-1);
    if(preview?.chart_preview&&base&&base.start_us>=preview.coverage_end_us&&base.start_us<preview.end_us){
      Object.assign(preview,{high:Math.max(preview.high,base.high),low:Math.min(preview.low,base.low),close:base.close,
        volume:preview.volume!=null&&base.volume!=null?preview.volume+base.volume:null,received_us:base.received_us});
    }
    const last=result.at(-1);
    if(f&&f.complete===false&&f.end_us>live.server_us){
      if(last?.chart_preview&&f.start_us===last.start_us&&last.coverage_complete!==false)result.pop();
      if(!result.length||f.start_us>result.at(-1).start_us)result.push(f);
    }
    // Closing REST bars arrive after the live interval ends. Retain the last
    // observed preview briefly while waiting, without admitting it as confirmed.
    if(live){const times=new Set(result.map(c=>c.start_us));for(const c of previous){if(c.complete!==false||c.chart_preview||times.has(c.start_us)||live.server_us-c.end_us>60e6)continue;result.push({...c,awaiting_close:live.server_us>=c.end_us});times.add(c.start_us);}result.sort((a,b)=>a.start_us-b.start_us);}
    return result;
  }
  const sample=c=>({time:c.start_us/1e6,open:c.open,high:c.high,low:c.low,close:c.close});
  const same=(a,b)=>a.start_us===b.start_us&&['open','high','low','close'].every(k=>a[k]===b[k]);
  function sync(series,previous,next,reset=false){
    const prefix=!reset&&previous.length&&next.length>=previous.length&&previous.every((c,i)=>c.start_us===next[i]?.start_us&&(i>=previous.length-2||same(c,next[i])));
    if(!prefix){series.setData(next.map(sample));return 'replace';}
    for(let i=Math.max(0,previous.length-2);i<next.length;i++)if(!previous[i]||!same(previous[i],next[i]))series.update(sample(next[i]),i<previous.length-1);
    return 'update';
  }
  function legend(c, symbol, frame) {
    if(!c)return `${symbol} · ${frame} · Closed + forming preview`;
    const price=v=>Number(v).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
    return `O ${price(c.open)}  H ${price(c.high)}  L ${price(c.low)}  C ${price(c.close)}`+
      (c.volume==null?' · Volume unavailable':` · ${c.price_basis==='captured_trade_receipts'?'Captured vol':c.volume_unit==='ticks'?'Broker ticks':'Vol'} ${Number(c.volume).toLocaleString('en-US')} ${c.volume_unit==='ticks'?'':c.volume_unit||''}`)+
      ` · ${c.awaiting_close?'AWAITING CONFIRMED CLOSE':c.complete===false?'FORMING':'CLOSED'}${c.coverage_complete===false?' · PARTIAL native history':''}${c.chart_only?' · chart summary':''}${c.price_basis==='captured_trade_receipts'?' bucket · coverage UNVERIFIED':c.complete===false?' · volume snapshot':''}`;
  }
  function canUpdate(previous, next) {
    const last=next.at(-1);
    return !!last&&(!previous||last.start_us>=previous.start_us)&&
      (previous?.complete!==false||next.some(c=>c.start_us===previous.start_us));
  }
  function countdown(live, nowUs) {
    if(!live||live.status==='offline')return 'Archive · no live countdown';
    if(nowUs-live.server_us>5e6)return 'Live updates paused';
    if(live.timeframe?.endsWith('t'))return live.forming?live.forming.prints_remaining+' trades left':'Waiting for received trades';
    const end=live.forming?.end_us||live.period?.end_us;
    if(!end)return 'Waiting for interval';
    if(nowUs>=end)return 'Confirming next interval…';
    const total=Math.ceil((end-nowUs)/1e6),hours=Math.floor(total/3600),minutes=Math.floor(total%3600/60),seconds=total%60;
    const timer=(hours?hours+':':'')+String(minutes).padStart(2,'0')+':'+String(seconds).padStart(2,'0');
    return `Closes in ${timer}${live.forming?'':' · awaiting bar'}`;
  }
  function priceFresh(live,nowUs){
    if(!live?.forming||live.status==='offline'||nowUs-live.server_us>=5e6||nowUs>=live.forming.end_us)return false;
    const stamp=live.forming.received_us;
    return Number.isFinite(stamp)?nowUs-stamp>=-5e6&&nowUs-stamp<10e6:Number.isFinite(live.rest_age_s)&&live.rest_age_s>=0&&live.rest_age_s<10;
  }
  return {bars,legend,countdown,canUpdate,priceFresh,sync};
})();
