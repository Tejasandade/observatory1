"use strict";
// Recorded displayed depth plus live samples; never traded volume or stops.
window.ChartLiquidity=(()=>{
 const liveSamples=new Map(),owners=new Set();
 const capacity=market=>[...owners].some(o=>o.enabled&&o.market===market)?600:12;
 function trimSamples(){for(const [market,rows] of liveSamples){const cap=capacity(market);if(rows.length>cap){rows.splice(0,rows.length-cap);for(const owner of owners)owner.trimmed?.(market);}}}
 function create({key="",dirty=()=>window.dispatchEvent(new Event("chart-overlay-change"))}={}){
  const scoped=name=>key?key+"-"+name:name, storage=name=>name+(key?"-"+key:"");
  let destroyed=false,paneVisible=true,epoch=0,activeMarket=null;const owner={enabled:false,market:null};owners.add(owner);
  const archives=liveSamples,histories=new Map(),requests=new Map(),normals=new Map(),normalCache=new Map(),rankCache=new Map(),mergedCache=new Map(),prepared=new WeakMap(),paintCache=new Map();let enabled=false,note=null,minimum=0,opacity=.55,showInset=false,showLevels=true,levelsNote=null,lastLevels='';
  owner.trimmed=market=>{for(const map of [mergedCache,normalCache,rankCache,paintCache])map.delete(market);};
  const compact=n=>window.ChartFlow?.compact(n)||Number(n).toLocaleString('en-US');
  function settings(){return {minimum,opacity,showInset,showLevels};}
  function configure(v){if(Number.isFinite(v.minimum))minimum=Math.max(0,v.minimum);if(Number.isFinite(v.opacity))opacity=Math.max(.1,Math.min(.9,v.opacity));if(typeof v.showInset==='boolean')showInset=v.showInset;if(typeof v.showLevels==='boolean')showLevels=v.showLevels;try{localStorage.setItem(storage('observatory-depth-style-v1'),JSON.stringify(settings()));}catch{}if(!destroyed)dirty();}
  const coverage=b=>b?.coverage==='full_book_checked'?'full book · sequence / CRC checked':b?.coverage==='top_15_snapshot'?'top 15':'REST depth';
  const freshBook=(b,now)=>!!b&&[b.event_us,b.received_us,now].every(Number.isFinite)&&now-b.event_us>=-5e6&&now-b.event_us<=10e6&&now-b.received_us>=-5e6&&now-b.received_us<=10e6;
  function visibleBook(book,chart,bars){if(!chart)return true;const range=chart.timeScale().getVisibleRange?.();if(!range||!Number.isFinite(range.from)||!Number.isFinite(range.to))return false;const step=bars?.at(-1)?bars.at(-1).end_us-bars.at(-1).start_us:0;return book.event_us>=range.from*1e6&&book.event_us<range.to*1e6+step;}
  function rankedLevels(books,now){
    const last=books.at(-1);if(!freshBook(last,now))return [];
    const mid=(last.bids[0]?.price+last.asks[0]?.price)/2;if(!Number.isFinite(mid)||mid<=0)return [];
    const recent=books.filter(b=>b.event_us>=last.event_us-60e6),maps=recent.map(b=>({book:b,bids:new Map(b.bids.map(l=>[l.price,l.size])),asks:new Map(b.asks.map(l=>[l.price,l.size])),bounds:{bids:[b.bids.at(-1)?.price,b.bids[0]?.price],asks:[b.asks[0]?.price,b.asks.at(-1)?.price]}}));
    const result=[];
    for(const side of ['bids','asks'])for(const l of last[side]){
      if(l.size<minimum||Math.abs(l.price-mid)>mid*.01)continue;
      const observed=maps.filter(x=>x[side].has(l.price)||(!x.book.display_price_min||l.price>=x.book.display_price_min&&l.price<=x.book.display_price_max)&&(x.book.coverage==='full_book_checked'||l.price>=x.bounds[side][0]&&l.price<=x.bounds[side][1])),seen=observed.filter(x=>x[side].has(l.price)).length,first=observed[0];
      const persistence=seen/(observed.length||1),old=first?first[side].get(l.price)??0:null;
      result.push({...l,side:side==='bids'?'Bid':'Ask',seen,samples:observed.length,persistence,delta:old==null?null:l.size-old,score:l.size*(.5+.5*persistence)});
    }
    return result.sort((a,b)=>b.score-a.score).slice(0,12);
  }
  function colour(size,normal){
    const strength=Math.min(1,Math.sqrt(size/Math.max(1,normal))),a=[30,92,153],b=[255,198,77],c=[255,249,216],mix=strength<.65?strength/.65:(strength-.65)/.35,from=strength<.65?a:b,to=strength<.65?b:c;
    return '#'+from.map((v,i)=>Math.round(v+(to[i]-v)*mix).toString(16).padStart(2,'0')).join('')+Math.round(255*opacity*(.25+.75*strength)).toString(16).padStart(2,'0');
  }
  function prepare(book){let p=prepared.get(book);if(p)return p;const levels=[...book.bids,...book.asks],prices=levels.map(l=>l.price).sort((a,b)=>a-b);let gap=Infinity;for(let i=1;i<prices.length;i++)if(prices[i]>prices[i-1])gap=Math.min(gap,prices[i]-prices[i-1]);p={levels,gap:Number.isFinite(gap)?gap:.1};prepared.set(book,p);return p;}
  function scaleFor(books){const sizes=[];for(const b of books){const levels=prepare(b).levels,stride=Math.max(1,Math.ceil(levels.length/32));for(let i=0;i<levels.length;i+=stride)if(levels[i].size>0)sizes.push(levels[i].size);}sizes.sort((a,b)=>a-b);return sizes[Math.floor(sizes.length*.95)]||1;}
  function mount(panel){
    const section=document.createElement('details'),title=document.createElement('summary');section.className='liquidity-settings';title.textContent='Liquidity · recorded resting orders';section.append(title);panel.append(section);panel=section;
    const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.id=scoped('show-liquidity-heatmap');
    try{enabled=localStorage.getItem(storage('observatory-liquidity-visible-v1'))==='true';}catch{}input.checked=enabled;owner.enabled=enabled&&paneVisible;
    label.append(input,document.createTextNode('Show exchange resting-depth heatmap'));panel.append(label);
    note=document.createElement('small');note.id=scoped('liquidity-coverage');note.textContent='The server records displayed depth independently of this switch. Enable to read saved history; gaps stay empty.';panel.append(note);
    input.onchange=()=>{enabled=input.checked;owner.enabled=enabled&&paneVisible;if(!enabled){reset();trimSamples();}try{localStorage.setItem(storage('observatory-liquidity-visible-v1'),String(enabled));}catch{}if(!destroyed)dirty();};
    try{const saved=JSON.parse(localStorage.getItem(storage('observatory-depth-style-v1'))||'{}');configure(saved);}catch{}
    const controls=document.createElement('div');controls.className='depth-controls';
    const minLabel=document.createElement('label'),min=document.createElement('input');min.type='number';min.min='0';min.step='any';min.value=String(minimum);min.id=scoped('liquidity-minimum');minLabel.append(document.createTextNode('Minimum contracts per price'),min);min.onchange=()=>configure({minimum:Number(min.value)});
    const alphaLabel=document.createElement('label'),alpha=document.createElement('input');alpha.type='range';alpha.min='10';alpha.max='90';alpha.value=String(opacity*100);alpha.id=scoped('liquidity-opacity');alphaLabel.append(document.createTextNode('Heatmap opacity'),alpha);alpha.oninput=()=>configure({opacity:Number(alpha.value)/100});
    const insetLabel=document.createElement('label'),inset=document.createElement('input');inset.type='checkbox';inset.checked=showInset;inset.id=scoped('liquidity-inset');insetLabel.append(inset,document.createTextNode('Show separate 10-minute depth view'));inset.onchange=()=>configure({showInset:inset.checked});
    const levelLabel=document.createElement('label'),levelInput=document.createElement('input');levelInput.type='checkbox';levelInput.checked=showLevels;levelInput.id=scoped('liquidity-mark-levels');levelLabel.append(levelInput,document.createTextNode('Mark large current bid / ask orders'));levelInput.onchange=()=>configure({showLevels:levelInput.checked});
    controls.append(minLabel,alphaLabel,insetLabel,levelLabel);panel.append(controls);
    const guide=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('p');summary.textContent='How to read resting liquidity';text.className='depth-guide';
    text.textContent='Time runs left → right; price runs bottom → top. Blue = smaller displayed size, amber = larger, pale = largest in this window. The colour represents quantity, not buy/sell pressure. Bid levels are buy limit liquidity; ask levels are sell limit liquidity. Full books check every sequence and the exchange checksum; saved history samples a checked state about every five seconds. Earlier snapshots may contain only the top 15. Large horizontal bands repeatedly observed at the same price are levels to inspect with price and executed trades. Current markers rank nearby levels (within 1% of price) by size × (0.5 + 0.5 × observed persistence). Seen n/m counts saved observations, not proof of uninterrupted orders. Size change is net displayed quantity change in the last minute; it cannot separate new orders, cancellations and executions. Stops and hidden orders are not publicly visible. Gaps and history before our recorder began stay empty; no older orders are invented.';
    guide.append(summary,text);levelsNote=document.createElement('pre');levelsNote.id=scoped('liquidity-levels');levelsNote.textContent='Waiting for current displayed orders.';guide.append(levelsNote);panel.append(guide);
  }
  function storedSamples(market){
    const cached=mergedCache.get(market),tail=archives.get(market)?.at(-1)?.received_us,history=histories.get(market);if(cached&&cached.tail===tail&&cached.history===history)return cached.values;
    const h=histories.get(market),merged=new Map();for(const b of [...h?.samples||[],...h?.recent_samples||[],...archives.get(market)||[]])merged.set(b.event_us,b);
    const values=[...merged.values()].sort((a,b)=>a.event_us-b.event_us);mergedCache.set(market,{values,tail,history});return values;
  }
  function requestHistory(s,bars,range){
    if(destroyed||!paneVisible||!enabled||!s.instrument?.startsWith('delta:')||/[st]$/.test(s.timeframe)||typeof fetch!=='function')return;
    const left=bars[Math.max(0,Math.min(bars.length-1,Math.floor(range?.from??0)))],right=bars[Math.max(0,Math.min(bars.length-1,Math.ceil(range?.to??bars.length-1)))];
    if(!left||!right)return;
    const end=Math.min(right.end_us,(Math.floor(s.server_us/60e6)+1)*60e6),start=Math.max(left.start_us,end-366*86400e6);if(end<=start)return;
    const visible=bars.filter(b=>b.start_us>=start&&b.start_us<end),low=Math.min(...visible.map(b=>b.low)),high=Math.max(...visible.map(b=>b.high)),pad=Math.max((high-low)*.1,high*.002),priceMin=Math.max(.000001,low-pad),priceMax=high+pad;
    const key=start+'/'+end+'/'+priceMin+'/'+priceMax,old=requests.get(s.instrument);if(old?.key===key&&Date.now()-old.at<60000)return;
    if(old?.pending||old&&Date.now()-old.at<5000)return;
    const job={key,at:Date.now(),pending:true,epoch,controller:new AbortController()};requests.set(s.instrument,job);job.timeout=setTimeout(()=>job.controller.abort(),12000);job.timeout?.unref?.();
    if(note)note.textContent='Loading saved Delta depth for this chart window…';
    fetch('/api/depth-history?instrument='+encodeURIComponent(s.instrument)+'&start='+start+'&end='+end+'&limit=1200'+(Number.isFinite(priceMin+priceMax)?'&price_min='+priceMin+'&price_max='+priceMax:''),{signal:job.controller.signal})
      .then(r=>{if(!r.ok)throw Error('Saved depth unavailable');return r.json();})
      .then(h=>{if(destroyed||job.epoch!==epoch)return;histories.set(s.instrument,h);mergedCache.delete(s.instrument);if(note)note.textContent=`Recorded since ${h.first_available_us?(window.ChartClock?.format(h.first_available_us)||new Date(h.first_available_us/1000).toISOString()):'no saved books'} · ${h.samples.length} sampled books in this window · ${coverage(s.book)}. Older snapshots retain their original coverage. Gaps stay empty; no hidden stops.`;})
      .catch(()=>{if(destroyed||job.epoch!==epoch)return;job.at=Date.now()-55000;if(note)note.textContent='Saved depth could not load. Live samples remain visible; retrying shortly.';})
      .finally(()=>{clearTimeout(job.timeout);job.pending=false;if(!destroyed&&job.epoch===epoch)dirty();});
  }
  function observe(s){
    if(destroyed||!s)return;
    if(activeMarket&&activeMarket!==s.instrument)reset();activeMarket=s.instrument;owner.market=s.instrument;trimSamples();
    if(!s.instrument?.startsWith('delta:')){if(note)note.textContent='No verified resting-depth heatmap for this feed.';return;}
    const b=s.book;
    if(!freshBook(b,s.server_us)){if(note)note.textContent='Depth stale / unavailable. Heatmap does not extend old orders into the present.';return;}
    const list=archives.get(s.instrument)||[],last=list.at(-1);
    if(!last||last.received_us!==b.received_us){list.push({event_us:b.event_us,received_us:b.received_us,bids:b.bids.map(x=>({...x})),asks:b.asks.map(x=>({...x})),coverage:b.coverage,display_price_min:b.display_price_min,display_price_max:b.display_price_max});const cap=capacity(s.instrument);if(list.length>cap)list.splice(0,list.length-cap);archives.set(s.instrument,list);mergedCache.delete(s.instrument);if(!destroyed)dirty();}
    if(note&&!histories.has(s.instrument)&&!requests.get(s.instrument)?.pending)note.textContent='Live Delta samples available. Enable the heatmap to load recorded depth for the visible chart window.';
  }
  function insetData(s){
    const all=storedSamples(s.instrument),last=all.at(-1);if(!last)return null;
    const samples=all.filter(b=>b.event_us>=last.event_us-600e6),levels=samples.flatMap(b=>[...b.bids,...b.asks]).filter(l=>Number.isFinite(l.price)&&Number.isFinite(l.size)&&l.size>0);
    if(!levels.length)return null;
    const prices=[...new Set(levels.map(l=>l.price))].sort((a,b)=>a-b),gap=prices.length>1?Math.min(...prices.slice(1).map((p,i)=>p-prices[i])):Math.max(.01,prices[0]*.000001),pad=Math.max(gap,(prices.at(-1)-prices[0])*.05);
    return {samples,first:samples[0].event_us,end:last.event_us+2.5e6,low:prices[0]-pad,high:prices.at(-1)+pad,gap,fresh:freshBook(last,s.server_us),coverage:last.coverage};
  }
  function paintInset(ctx,w,h,s,palette,normal){
    if(w<320||h<190)return;
    const d=insetData(s),bw=Math.min(310,Math.max(230,w*.3)),bh=Math.min(205,h-65),x=w-bw-12,y=58,v=ChartAppearance.values();
    ctx.save();ctx.fillStyle=v.background+'f5';ctx.fillRect(x,y,bw,bh);ctx.strokeStyle=v.grid;ctx.lineWidth=1;ctx.setLineDash([]);ctx.strokeRect(x,y,bw,bh);
    ctx.fillStyle=v.text;ctx.font='11px Segoe UI,sans-serif';ctx.fillText(`Delta resting depth · ${d?(d.fresh?'LIVE':'STALE'):'WAITING'}`,x+9,y+17);
    if(!d){ctx.font='10px Segoe UI,sans-serif';ctx.fillText('Waiting for fresh displayed depth.',x+9,y+40);ctx.fillText('No historical orders reconstructed.',x+9,y+57);ctx.restore();return;}
    const left=x+9,right=x+bw-63,top=y+31,bottom=y+bh-41,tw=right-left,ph=bottom-top,px=t=>left+(t-d.first)/(d.end-d.first)*tw,py=p=>bottom-(p-d.low)/(d.high-d.low)*ph;
    ctx.save();ctx.beginPath();ctx.rect(left,top,tw,ph);ctx.clip();
    const cellH=Math.max(2,Math.min(8,d.gap/(d.high-d.low)*ph));
    for(let i=0;i<d.samples.length;i++){
      const b=d.samples[i],until=Math.min(d.end,b.event_us+5e6,d.samples[i+1]?.event_us??b.event_us+2.5e6),sx=px(b.event_us),sw=Math.max(1,px(until)-sx);
      for(const l of [...b.bids,...b.asks]){if(!(l.size>0)||l.size<minimum)continue;ctx.fillStyle=colour(l.size,normal);ctx.fillRect(sx,py(l.price)-cellH/2,sw,cellH);}
    }
    ctx.restore();ctx.font='10px Segoe UI,sans-serif';ctx.fillStyle=v.text;
    for(const p of [d.high,(d.high+d.low)/2,d.low])ctx.fillText(p.toFixed(2),right+5,Math.max(top+8,Math.min(bottom,py(p)+3)));
    const clock=t=>window.ChartClock?ChartClock.shortTime(t):new Date(t/1000).toISOString().slice(11,19);
    ctx.fillText(`${clock(d.first)} – ${clock(d.end-2.5e6)} ${window.ChartClock?ChartClock.label():'UTC'}`,left,bottom+15);
    ctx.fillText(`${d.samples.length} samples · ${coverage(d)}`,left,bottom+30);ctx.restore();
  }
  function paint(ctx,w,h,chart,series,s,bars){
    if(!enabled||!s?.instrument?.startsWith('delta:')||/[st]$/.test(s.timeframe)||!bars.length)return;
    const scale=chart.timeScale();requestHistory(s,bars,scale.getVisibleLogicalRange?.());
    const all=storedSamples(s.instrument),first=bars[Math.max(0,Math.floor(scale.getVisibleLogicalRange?.()?.from||0))]?.start_us||bars[0].start_us,last=bars[Math.min(bars.length-1,Math.ceil(scale.getVisibleLogicalRange?.()?.to??bars.length-1))]?.end_us||bars.at(-1).end_us;
    const books=all.filter(b=>b.event_us>=first&&b.event_us<last),spacing=scale.options().barSpacing,cacheKey=first+'/'+last+'/'+books.length+'/'+books.at(-1)?.received_us;
    let cached=normalCache.get(s.instrument);if(!cached||cached.key!==cacheKey){cached={key:cacheKey,value:scaleFor(books)};normalCache.set(s.instrument,cached);}const normal=cached.value;
    normals.set(s.instrument,normal);
    const firstX=scale.timeToCoordinate(bars[0].start_us/1e6),lastX=scale.timeToCoordinate(bars.at(-1).start_us/1e6);
    const layerKey=cacheKey+'/'+w+'/'+h+'/'+spacing+'/'+firstX+'/'+lastX+'/'+series.priceToCoordinate(bars[0].low)+'/'+series.priceToCoordinate(bars[0].low+1)+'/'+minimum+'/'+opacity;
    const prior=paintCache.get(s.instrument);if(prior?.key===layerKey&&prior.books===all&&ctx.drawImage){ctx.drawImage(prior.canvas,0,0);return;}
    const original=ctx;let canvas;
    if(ctx.drawImage&&typeof document!=='undefined'){canvas=document.createElement('canvas');canvas.width=Math.ceil(w);canvas.height=Math.ceil(h);const off=canvas.getContext?.('2d');if(off)ctx=off;else canvas=null;}
    ctx.save();ctx.beginPath();ctx.rect(0,0,w,h);ctx.clip();
    for(let i=0;i<books.length;i++){
      const b=books[i],stamp=b.event_us;let lo=0,hi=bars.length;while(lo<hi){const mid=(lo+hi)>>1;if(bars[mid].start_us<=stamp)lo=mid+1;else hi=mid;}
      const c=bars[lo-1];if(!c||stamp>=c.end_us)continue;const duration=c.end_us-c.start_us,origin=scale.timeToCoordinate(c.start_us/1e6);if(origin==null)continue;
      const x=origin+(stamp-c.start_us)/duration*spacing;if(x<0||x>w)continue;
      // Stop each sample after at most five seconds; never bridge a feed gap.
      const width=Math.max(1,Math.min(spacing,spacing*Math.min(5e6,Math.max(0,(books[i+1]?.event_us||stamp+2.5e6)-stamp))/duration));
      const p=prepare(b);
      for(const level of p.levels){const y=series.priceToCoordinate(level.price);if(y==null||y<0||y>h||!(level.size>0)||level.size<minimum)continue;const height=Math.max(1,Math.min(8,Math.abs(series.priceToCoordinate(level.price+p.gap)-y)));ctx.fillStyle=colour(level.size,normal);ctx.fillRect(x,y-height/2,width,height);}
    }
    ctx.restore();
    if(canvas){paintCache.set(s.instrument,{key:layerKey,books:all,canvas});original.drawImage(canvas,0,0);}
  }
  function legend(ctx,w,h,s,series,chart,bars){
    if(!enabled||!s?.instrument?.startsWith('delta:')||/[st]$/.test(s.timeframe))return;
    s={...s,server_us:Math.max(s.server_us||0,s.live?.server_us||0)};
    const books=storedSamples(s.instrument),normal=normals.get(s.instrument)||scaleFor(books),v=ChartAppearance.values();
    const book=books.at(-1),fresh=freshBook(book,s.server_us),currentWindow=!!book&&!s.chart_pinned&&visibleBook(book,chart,bars);
    ctx.save();ctx.fillStyle=v.text;ctx.font='10px Segoe UI,sans-serif';ctx.fillText(currentWindow?'Resting orders · blue → amber → pale = more contracts':'Recorded resting orders · historical window · current markers hidden',12,45);ctx.restore();
    const rankKey=book?.received_us+'/'+books.length+'/'+minimum;let cached=rankCache.get(s.instrument);if(!cached||cached.key!==rankKey){cached={key:rankKey,levels:rankedLevels(books,s.server_us)};rankCache.set(s.instrument,cached);}const ranked=fresh?cached.levels:[],lines=['LARGE VISIBLE LEVELS · '+(fresh?coverage(book):'stale / unavailable'),'Price        Side  Contracts   Seen     Net size change'];
    for(const l of ranked.slice(0,6))lines.push(l.price.toFixed(2).padEnd(13)+l.side.padEnd(6)+compact(l.size).padEnd(12)+(l.seen+'/'+l.samples).padEnd(9)+(l.delta==null?'—':(l.delta>0?'+':'')+compact(l.delta)));
    if(showLevels&&series&&currentWindow&&fresh){
      const used=[];ctx.save();ctx.font='10px Segoe UI,sans-serif';ctx.lineWidth=1;ctx.setLineDash([2,4]);
      for(const l of ranked){if(l.seen<3||l.persistence<.7)continue;const y=series.priceToCoordinate(l.price);if(y==null||y<65||y>h-20||used.some(v=>Math.abs(v-y)<18))continue;used.push(y);if(used.length>6)break;const col=ChartAppearance.palette()[l.side==='Bid'?'green':'red'];ctx.strokeStyle=col+'a0';ctx.beginPath();ctx.moveTo(w-155,y);ctx.lineTo(w,y);ctx.stroke();const text=l.side+' resting '+compact(l.size),tw=ctx.measureText(text).width;ctx.fillStyle=v.background+'e0';ctx.fillRect(w-tw-10,y-15,tw+8,14);ctx.fillStyle=col;ctx.fillText(text,w-tw-6,y-4);}
      ctx.restore();
    }
    lines.push('Window colour ceiling: ≈'+compact(normal)+' contracts (sampled 95th percentile).','Markers: at least 3 observations, present in ≥70% of the observed samples.','Minimum shown: '+compact(minimum)+' contracts. No hidden stops.');
    const text=lines.join('\n');if(levelsNote&&text!==lastLevels){levelsNote.textContent=text;lastLevels=text;}
    if(showInset&&currentWindow)paintInset(ctx,w,h,s,ChartAppearance.palette(),normal);
  }
  function cancel(){epoch++;for(const job of requests.values()){clearTimeout(job.timeout);job.controller?.abort();}requests.clear();}
  function reset(){cancel();for(const map of [histories,normals,normalCache,rankCache,mergedCache,paintCache])map.clear();lastLevels='';}
  return {mount,observe,paint,legend,insetData,visibility(value){if(paneVisible===value)return;paneVisible=value;owner.enabled=enabled&&paneVisible;if(!paneVisible){reset();trimSamples();}else if(!destroyed)dirty();},samples:storedSamples,requestHistory,settings,configure,colour,rankedLevels,reset,destroy(){destroyed=true;owners.delete(owner);reset();trimSamples();}};
 }
 return {...create(),create};
})();
