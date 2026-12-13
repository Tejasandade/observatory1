"use strict";
// Every replay overlay is a projection of revealed closes. Live data is never
// consulted here; receipt splits are final saved samples, not OHLC estimates.
window.ReplayContext=(()=>{
 function flow(source,bars){
  if(!source)return null;const allowed=new Set(bars.map(b=>b.start_us)),cutoff=bars.at(-1)?.end_us||0;
  const rows=(source.bars||[]).filter(b=>allowed.has(b.start_us)&&b.end_us<=cutoff);
  return {...source,bars:rows,gaps:(source.gaps||[]).filter(g=>g.received_us<=cutoff),server_us:cutoff,
   capture_start_us:source.capture_start_us<=cutoff?source.capture_start_us:null,
   last_receipt_us:null,note:'Final saved executions in revealed candles; coverage remains unverified. Not original receipt-time playback.'};
 }
 function patterns(source,bars){
  const cutoff=bars.at(-1)?.end_us||0;
  const zones=(source?.zones||[]).filter(z=>z.confirmed_us<=cutoff).map(z=>{
   let touch=null,filled=null,overlap=null,invalidated=null,expected=z.confirmed_us,missing=false;
   for(const b of bars){if(b.start_us<z.confirmed_us)continue;missing ||= b.start_us!==expected;expected=b.end_us;
    if(touch==null&&b.low<=z.upper&&b.high>=z.lower)touch=b.end_us;
    if(filled==null&&(z.direction==='bullish'?b.low<=z.lower:b.high>=z.upper))filled=b.end_us;
    if(overlap==null&&b.low<=z.origin_high&&b.high>=z.origin_low)overlap=b.end_us;
    if(invalidated==null&&(z.direction==='bullish'?b.close<z.origin_low:b.close>z.origin_high))invalidated=b.end_us;
   }
   return {...z,gap_first_observed_touch_us:touch,gap_filled_us:filled,origin_first_observed_overlap_us:overlap,
    origin_invalidated_us:invalidated,path_gap:missing,status_available_us:cutoff,
    gap_status:filled?'filled':missing?'unknown_gap':touch?'partial':'untouched',
    origin_status:invalidated?'invalidated':missing?'unknown_gap':overlap?'overlapped':'untouched'};
  });
  return {...source,zones,observed_through_us:cutoff,available_us:cutoff,bar_count:bars.length,
   candidate_count:zones.length,truncated_count:0,gap_count:bars.slice(1).filter((b,i)=>b.start_us!==bars[i].end_us).length,
   history_basis:'Recomputed from revealed final candle revisions only.'};
 }
 function snapshot(report,index,metadata,source){
  const bars=report.bars.slice(0,index+1),features=report.timeline.slice(0,index+1).map(t=>t.feature).filter(Boolean);
  return {replay_context:true,instrument:report.instrument,timeframe:report.timeframe,metadata,product:{tick_size:report.settings.tick_size},
   candles:bars,server_us:bars.at(-1)?.end_us,features,flow:flow(source,bars),chart_patterns:patterns(report.chart_patterns,bars)};
 }
 return {flow,patterns,snapshot};
})();
