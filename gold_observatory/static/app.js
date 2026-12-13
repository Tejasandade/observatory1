"use strict";
const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = (v, d = 2) => v == null || !Number.isFinite(v) ? "—" : v.toLocaleString("en-US", {minimumFractionDigits:d, maximumFractionDigits:d});
const pct = v => v == null ? "—" : `${num(v * 100, 1)}%`;
const utc = v => ChartClock.format(v);
const age = v => v == null ? "—" : v < 120 ? `${num(Math.max(0, v), 0)}s` : v < 7200 ? `${num(v / 60, 1)}m` : `${num(v / 3600, 1)}h`;
const human = v => String(v ?? "unavailable").replaceAll("_", " ");
let state = null, frame = "1m", selectedStart = null, requestId = 0;
let initialChartLink=true;
let serverOffset = 0, lastSuccess = 0, activeRequest = null;
let chartArchive=null,chartPinned=false,historyBootstrapped='',chartHistoryBusy=false,chartHistoryGeneration=0,chartHistoryCursor=null,historyExhausted=false,historyRetryAt=0;
let mtlProjection=null,mtlKey='',mtlFocus=null,mtlPending='',mtlReadAt=0,mtlGeneration=0;
let inspectorMode='live';
let liveStream=null,liveKey='',liveMessage=null;
let liveTransportState=null;
let resumedAt=0;
const workspaceHidden=()=>document.visibilityState==='hidden';
const waitingAfterResume=()=>lastSuccess<resumedAt&&Date.now()-resumedAt<15000&&navigator.onLine!==false;
const frameGroups={Ticks:['1t','10t','100t','1000t'],Seconds:['1s','5s','10s','15s','30s','45s'],Minutes:['1m','2m','3m','5m','10m','15m','30m','45m'],Hours:['1h','2h','3h','4h','6h','8h','12h'],Calendar:['1d','1w','1M','3M','6M','12M']};
const frameLabel=f=>({'1w':'1 week','1M':'1 month','3M':'3 months','6M':'6 months','12M':'1 year'}[f]||f);
for(const [name,frames] of Object.entries(frameGroups)){const group=document.createElement('optgroup');group.label=name;group.replaceChildren(...frames.map(f=>new Option(frameLabel(f),f)));$('timeframe-select').append(group);}
$('timeframe-select').value=frame;
const levelFrame=$('level-form').elements.timeframe;levelFrame.replaceChildren(...Object.entries(frameGroups).filter(([name])=>!['Ticks','Seconds'].includes(name)).flatMap(([,frames])=>frames).map(f=>new Option(frameLabel(f),f)));levelFrame.value='4h';


async function refresh() {
  const id = ++requestId;
  if (activeRequest) activeRequest.abort();
  const controller = new AbortController();activeRequest = controller;
  const timeout = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetch(`/api/state?instrument=${encodeURIComponent($("instrument").value)}&timeframe=${frame}`, {signal: activeRequest.signal});
    if(response.status===401){window.WorkspaceSessionExpired?.();return;}
    if (!response.ok) throw new Error(`Local API returned ${response.status}`);
    const data = await response.json();
    if (id !== requestId) return;
    if(chartArchive){const incoming=chartPinned?{...data,candles:data.candles.filter(c=>c.start_us>=chartArchive.candles[0]?.start_us&&c.start_us<=chartArchive.candles.at(-1)?.start_us)}:data;chartArchive=ChartMath.merge(chartArchive,incoming);Object.assign(data,chartArchive);data.chart_pinned=chartPinned;}
    const leg=data.drawings.find(d=>d.kind==='leg'&&d.id===mtlFocus)||data.drawings.find(d=>d.kind==='leg');
    const legKey=leg?leg.id+'/'+leg.created_us:'';
    data.methodology=legKey&&legKey===mtlKey?mtlProjection:null;
    if(liveMessage?.instrument===data.instrument&&liveMessage.timeframe===data.timeframe&&liveMessage.server_us>data.live?.server_us)data.live=liveMessage;
    state = data; lastSuccess = Date.now(); serverOffset = data.server_us / 1000 - lastSuccess;
    connectLive();
    if(render()===false)return;
    window.ChartWorkbench?.changed(state);
    analyseLeg();
    const historyKey=data.instrument+'/'+frame;if(historyBootstrapped!==historyKey){historyBootstrapped=historyKey;const generation=chartHistoryGeneration;if(data.view?.derived||data.candles.length<150)setTimeout(()=>{if(generation===chartHistoryGeneration)loadChartHistory(data.server_us,true,true);},150);}
  } catch (error) {
    if (waitingAfterResume() || id !== requestId || error.name === "AbortError" || lastSuccess&&Date.now()-lastSuccess<15000) return;
    $("banner").textContent = "Local service unavailable. Displayed values are retained observations, not a current feed.";
    $("banner").classList.add("bad");
    $("connection").textContent = "DISCONNECTED"; $("connection").className = "badge error";
  } finally { clearTimeout(timeout); }
}

function connectLive(){
  if(!state)return;const transport=state.delivery?.live_transport||'sse',key=state.instrument+'/'+state.timeframe+'/'+transport;if(key===liveKey)return;
  liveStream?.close();liveKey=key;liveMessage=null;
  liveStream=LiveTransport.connect({transport,url:`/api/${transport==='poll'?'live-snapshot':'live'}?instrument=${encodeURIComponent(state.instrument)}&timeframe=${state.timeframe}`,
    onState:value=>{if(key===liveKey)liveTransportState=value;},
    onRevoked:()=>window.WorkspaceSessionExpired?.(),
    onMessage:m=>{if(!state||m.instrument!==state.instrument||m.timeframe!==state.timeframe||key!==liveKey||m.server_us<(state.live?.server_us||0))return;
      const recovering=lastSuccess&&Date.now()-lastSuccess>15000;
      lastSuccess=Date.now();liveMessage=m;state.live=m;if(m.captured_bars)state.candles=m.captured_bars;if(m.flow)state.flow=m.flow;if(m.entry_assistant)state.entry_assistant={...m.entry_assistant,history:state.entry_assistant?.history||[]};serverOffset=m.server_us/1000-Date.now();ChartDesk.live(m);renderLive();if(recovering)render();}});
}
function renderLive(){
  if(!state)return;const m=state.live,now=(Date.now()+serverOffset)*1000,q=m?.quote||state.quote,t=m?.last_trade;
  const fresh=x=>x&&now-x.received_us<15e6&&now-x.event_us<15e6&&now-x.event_us>=-5e6;
  if(!window.ReplayWorkbench?.active()){
  $('chart-live-quote').textContent=(t?`Last trade ${num(t.price)}${fresh(t)?'':' · STALE'} · `:'')+(q?`Bid ${num(q.bid)} / Ask ${num(q.ask)} · ${age((now-q.event_us)/1e6)}${fresh(q)?'':' · STALE'}`:'Bid/ask unavailable');
  $('chart-live-quote').classList.toggle('down',!fresh(q));
  $('chart-countdown').textContent=ChartLive.countdown(m,now);ChartDesk.countdown(m,now);
  $('chart-countdown').title=m?.period?`Interval closes ${utc(m.forming?.end_us||m.period.end_us)} · local ${new Date((m.forming?.end_us||m.period.end_us)/1000).toLocaleString()} · ${m.time_basis||'UTC intervals'}`:'Waiting for market interval';
  const notes=[m?.forming?'Forming candle is a preview · activity is a provider snapshot':'Waiting for provider forming interval', 'Research / flags / zones use confirmed closes'];
  if(state.delivery?.live_transport==='poll')notes.push('Pilot: snapshots requested ~1s after each response · network delay varies');
  if(state.metadata.source==='mt5')notes.push('XM demo · Bid candles · tick counts only · broker clock mapping estimated · closed admission delayed 30s');
  if(m?.clock_ahead_s>1)notes.push(`Provider trade clock leads receipt by ${num(m.clock_ahead_s,1)}s · countdown uses server UTC`);
  if(m?.rest_age_s>10&&m.forming)notes.push(`OHLC snapshot ${age(m.rest_age_s)} old`);
  if(m?.status==='offline')notes[0]='Offline observations';
  if(chartPinned)notes[0]='Historical chart window · header quotes and the depth inset show the live market';
  if(window.QuantDesk?.status())notes.push('Forecast paused: '+window.QuantDesk.status());
  $('chart-live-status').textContent=notes.join(' · ');$('chart-live-status').title=notes.join(' · ');
  if(inspectorMode==='live')renderLiveInspector();
  }
  renderAnalyst();
  renderEvidence();renderHorizons();window.EntryDesk?.render(state);window.AutonomousDesk?.render(state);window.ResearchDesk?.render(state);window.DeskPanels?.render(state);
}

function horizonText(f){
 const b=f.background;
 const p=f.live_preview;
 return `${f.text}${p?` Developing: ${p.change_bps>=0?'+':''}${num(p.change_bps)} bps from open; range $${num(p.range)}; ${Math.ceil(p.remaining_s/60)} min to close. Provisional.`:' Developing measurements unavailable.'}${b?` Background: ${b.momentum_bps>=0?'+':''}${num(b.momentum_bps)} bps over ${b.bars} observed closes; efficiency ${num(b.efficiency)}; ${b.gap_count} gaps.`:''}`;
}
function renderEvidence(){
 const a=state?.live?.analysis;if(!a)return;
 const paused=(Date.now()+serverOffset)*1000-a.server_us>10e6,r=a.closed_assessment;
 $('observations').innerHTML=(paused?['Live updates paused; displayed measurements are retained history.']:a.observations.length?a.observations:['Waiting for measurable evidence.']).map(x=>`<li>${esc(x)}</li>`).join('');
 $('evidence-basis').textContent=`${paused?'PAUSED':human(a.status).toUpperCase()} · updated ${utc(a.server_us)} · confirmed ${frame} ended ${utc(r?.event_us)}. Forming measurements can change before close.`;
 $('interpretation-state').textContent=paused?'Live explanation paused':a.headline;
 $('patterns').innerHTML=`<span class="pattern">${a.status==='live'&&!paused?'Developing / provisional':'Confirmed history / limited'}</span>${r?`<span class="pattern">Confirmed: ${esc(human(r.direction))}</span><span class="pattern">${esc(human(r.state))}</span>`:''}`;
 $('interpretation-basis').textContent=`Updated ${utc(a.server_us)}. Confirmed states change after a completed ${frame} bar is admitted; intrabar descriptions update separately.`;
}

function renderAnalyst(){
  const a=state?.live?.analysis;if(!a)return;
  const outdated=(Date.now()+serverOffset)*1000-a.server_us>10e6;
  const status=outdated?'paused':a.status;
  $('analyst-status').textContent=human(status).toUpperCase();
  $('analyst-status').className=`badge ${status==='live'?'ok':status==='limited'||status==='paused'?'stale':''}`;
  $('analyst-headline').textContent=outdated?'Analysis update paused — check connection':a.headline;
  $('analyst-strip-note').textContent=outdated?'Displayed conclusions have aged; current evidence is required.':a.cautions[0]||a.observations[0]||'Waiting for measurable context.';
  $('analyst-explanation').textContent=a.headline;
  $('analyst-evidence').innerHTML=a.observations.length?a.observations.map(x=>`<li>${esc(x)}</li>`).join(''):'<li>Waiting for current measurable observations.</li>';
  $('analyst-cautions').innerHTML=[...(outdated?['Live update paused; do not use old observations as current evidence.']:[]),...a.cautions].map(x=>`<li>${esc(x)}</li>`).join('')||'<li>No current data/cost flag from these checks. This is not clearance to trade.</li>';
  $('analyst-scenarios').innerHTML=a.scenarios.length?a.scenarios.map(x=>`<li>${esc(x)}</li>`).join(''):'<li>Waiting for contiguous current bars before establishing conditional range watches.</li>';
  $('analyst-horizons').innerHTML=a.horizons.map(h=>`<article><strong>${esc(human(h.name).toUpperCase())}</strong>${h.frames.map(f=>`<div><b>${esc(f.timeframe)}</b><span>${esc(horizonText(f))}</span><small>${esc(human(f.status))} · last close ${esc(utc(f.event_us))}</small></div>`).join('')}</article>`).join('');
  $('analyst-sources').innerHTML=a.sources.map(s=>`<article><strong>${esc(s.label)}</strong><small>${esc(s.role)}</small><p><b class="${s.quote_status==='fresh'?'up':'down'}">${esc(human(s.quote_status))} quote · ${esc(age(s.quote_age_s))}</b>${s.spread!=null?` · spread $${num(s.spread)}`:''}</p><p>5m: ${esc(s.context)}</p><small>${esc(s.volume_label)}</small></article>`).join('');
  $('analyst-source-policy').textContent=a.source_policy;
  const r=a.closed_assessment;
  $('analyst-provenance').textContent=r?`${a.version} · confirmed ${utc(r.event_us)} · available ${utc(r.available_us)} · ${r.input_event_ids.length} cited candle revisions · assessment ${r.id.slice(0,16)} · ${a.basis}`:a.basis;
}
function renderDecisionContext(){
  const context=state?.decision_context;if(!context)return;
  $('decision-cards').innerHTML=context.cards.map(c=>`<article><span>${esc(c.title)}</span><strong>${esc(c.value)}</strong><p>${esc(c.text)}</p></article>`).join('');
  const r=context.range_reference;
  $('decision-watch').textContent=r?`Watch the next close relative to the last 20-bar high ${num(r.upper)} and low ${num(r.lower)}. A push through and close back inside is a rejection observation; it is not proof of a stop hunt. Reference updates with each confirmed close.`:'Waiting for 20 contiguous current closed bars to establish a range reference.';
  $('decision-basis').textContent=(state.analysis_frame?'Context uses confirmed '+state.analysis_frame+' candles; chart interval is a separate captured-trade view. ':'')+context.basis+'. '+context.venue_note;
}

function render() {
  const s = state;
  const marketOptions=JSON.stringify((s.instruments||[]).map(m=>[m.id,m.selector_label]));
  if($('instrument').dataset.registry!==marketOptions){
    $('instrument').replaceChildren(...s.instruments.map(m=>new Option(m.selector_label,m.id)));
    $('instrument').value=s.instrument;$('instrument').dataset.registry=marketOptions;
  }
  if(initialChartLink){initialChartLink=false;const query=new URLSearchParams(location.search);
    const saved=query.has('instrument')||query.has('timeframe')?null:window.ChartGrid?.initialConfig?.();
    const market=query.get('instrument')||saved?.market,tf=query.get('timeframe')||saved?.frame;
    const requestedMarket=s.instruments.some(m=>m.id===market)?market:s.instrument;
    const requestedFrame=Object.values(frameGroups).flat().includes(tf)?tf:frame;
    if(requestedMarket!==s.instrument||requestedFrame!==frame){$('instrument').value=requestedMarket;setTimeout(()=>setFrame(requestedFrame),0);return false;}
  }
  for(const option of $('timeframe-select').options)option.disabled=/[st]$/.test(option.value)&&!s.instrument.startsWith('delta:');
  renderResearch();
  $("market-title").textContent = s.metadata.name;
  $("market-description").textContent = s.metadata.market;
  const latest = s.candles.at(-1);
  const freshQuote=s.quote && (s.server_us-s.quote.event_us)<45e6 && (s.server_us-s.quote.received_us)<45e6;
  renderLive();renderDecisionContext();
  $("last-price").textContent = freshQuote ? `${num(s.quote.bid)} / ${num(s.quote.ask)}` : num(latest?.close);
  $("price-label").textContent = latest ? `Closed ${frame} bar · ${utc(latest.end_us)}` : "No data for this instrument";
  if (freshQuote) $("price-label").textContent = `Displayed bid / ask · quote age ${age((s.server_us-s.quote.event_us)/1e6)}`;
  else if (s.quote) $("price-label").textContent += ` · Reference bid/ask ${num(s.quote.bid)} / ${num(s.quote.ask)} · quote age ${age((s.server_us-s.quote.event_us)/1e6)}`;
  const activeFeeds = s.health.filter(h => h.instrument === s.instrument);
  const candleHealth = s.selected_health || activeFeeds.find(h => h.channel === `candles:${frame}`);
  const status = s.fatal ? "error" : s.offline ? "offline" : candleHealth?.status || "waiting";
  const liveQuote=s.live?.analysis?.status==='live';
  $("connection").textContent = s.clock?.status==='unchecked'&&!s.offline?'UTC UNCHECKED':status==='older_closed_history'&&liveQuote?'LIVE QUOTES · OLDER CLOSE':status === "ok" ? liveQuote?'LIVE QUOTES':'CANDLES · QUOTE LIMITED' : human(status).toUpperCase();
  $("connection").className = `badge ${liveQuote?'ok':status}`;
  let banner = s.metadata.note;
  if(status==='older_closed_history')banner+=` Live forming interval; last confirmed ${frame} close ${utc(candleHealth.event_us)} is older. Background history remains available; missing intervals are not filled.`;
  if (status === "not_configured") banner = "XAU/USD is not configured. Set TIINGO_API_KEY on the server and restart. Entitled XAUUSD access must be verified; no substitute prices are displayed.";
  if (status === "stale" || status === "error") banner = `Selected candle feed is ${status}. Last market interval: ${utc(candleHealth?.event_us)}. ${candleHealth?.error || "Check feed health below; transport freshness and market freshness are separate."}`;
  if (s.offline) banner = "OFFLINE / persisted observations only. Live capture is disabled; original market timestamps are retained.";
  if (s.fatal) banner = s.fatal;
  $("banner").textContent = banner; $("banner").classList.toggle("bad", ["stale", "error"].includes(status));
  $("chart-empty").classList.toggle("hidden", !!s.candles.length||!!s.live?.forming);
  $("chart-empty").textContent = status === "not_configured" ? "XAU/USD needs an entitled Tiingo token." : s.view?.derived ? `No complete ${frameLabel(frame)} periods in captured ${s.view.base} data. Partial periods and gaps are excluded.` : s.flow?'Waiting for captured Delta trades. Seconds and tick history begins with collection; no missing bars are invented.':'No closed candles received. Check feed health below.';
  const optionsKey = `${s.instrument}/${s.timeframe}/${s.candles.length}/${latest?.start_us}`;
  if ($("candle-select").dataset.key !== optionsKey) {
    $("candle-select").replaceChildren(...s.candles.map(c => new Option(utc(c.start_us), String(c.start_us))));
    $("candle-select").dataset.key = optionsKey;
  }
  if (!s.candles.some(c => c.start_us === selectedStart)) selectedStart = null;
  $("candle-select").value = String(selectedStart || latest?.start_us || "");
  renderInspector(); window.EntryDesk?.render(state); renderHorizons(); renderFlow(); renderLevels(); renderHealth(); renderDesk(); drawChart();window.ResearchDesk?.render(state);
  $("capture-count").textContent = `${num(s.capture.features, 0)} feature revisions`;
  const captureStatus = document.querySelector(".research-status");
  captureStatus.childNodes[1].textContent = s.fatal ? " Capture failed " : s.offline ? " Offline archive " : " Research capture active ";
  $("journal-stats").textContent = `${num(s.capture.events, 0)} events / ${num(s.capture.raw_messages, 0)} raw messages`;
  const storage = $('storage-health');
  if(storage){
    const h=s.storage, gib=n=>`${num(n/1024**3,2)} GiB`;
    storage.textContent=!h||h.free_bytes==null?'Storage measurement unavailable':`Storage: journal ${gib(h.journal_bytes)} · drive free ${gib(h.free_bytes)}${h.growth_bytes_per_hour==null?' · growth measurement warming up':` · recent database growth ${gib(h.growth_bytes_per_hour)}/hour`}${h.status==='warning'?' · Low disk space':h.status==='critical'?' · Critically low disk space':''}`;
    storage.classList.toggle('bad',['warning','critical'].includes(h?.status));
  }
  $("versions").textContent = `${s.versions.features.toUpperCase()} / ${s.versions.detectors.toUpperCase()} / NO EXECUTION`;
}

function renderLiveInspector(){
 if(!state)return;const live=state.live,c=live?.forming,info=live?.inspector,o=info?.observation||{};
 $('inspect-live').setAttribute('aria-pressed','true');$('inspect-closed').setAttribute('aria-pressed','false');
 $('inspect-time').textContent=c?utc(c.start_us):'Waiting for forming candle';
 $('inspect-basis').textContent=c?`FORMING · ${pct(info.progress)} elapsed · ${num(info.remaining_s,0)}s to close · OHLC snapshot ${age(live.rest_age_s)} old`:'Live OHLC unavailable for this interval / feed. Closed mode remains available.';
 $('ohlc').innerHTML=['open','high','low','close'].map(k=>`<div><span>${k==='close'?'Now':k[0].toUpperCase()}</span>${num(c?.[k])}</div>`).join('');
 const q=live?.quote;
 const lagged=info?.lagged_reference;
 const rows=[['Live Bid / Ask',q?`${num(q.bid)} / ${num(q.ask)}`:'—'],['Current spread',q?num(q.ask-q.bid):'—'],['Range so far',num(o.range)],['Body / range',pct(o.body_ratio)],['Current position in range',pct(o.close_location)],['Upper / lower wick',`${num(o.upper_wick)} / ${num(o.lower_wick)}`],['Change from open',`${num(o.open_return_bps)} bps`],['Prior ATR · 14 closed bars',num(o.prior_atr14)],['Range / prior ATR',o.range_to_prior_atr==null?'—':`${num(o.range_to_prior_atr)}×`],[state.metadata.volume_unit==='ticks'?'Tick count / full-bar mean':'Volume / full-bar mean',o.volume_vs_full_bar_mean==null?'—':`${num(o.volume_vs_full_bar_mean)}×`]];
 $('metrics').innerHTML=rows.map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('');
 if(lagged){$('metrics').innerHTML+=`<div><dt>Older confirmed ATR · 14 bars</dt><dd>${num(lagged.atr14)}</dd></div><div><dt>Tick count / older full-bar mean</dt><dd>${lagged.volume_vs_full_bar_mean==null?'—':num(lagged.volume_vs_full_bar_mean)+'×'}</dd></div><p class="footnote">${esc(lagged.note)} Reference ended ${esc(utc(lagged.end_us))}.</p>`;}
 $('event-explanation').innerHTML=`<strong>Developing observations</strong><p>${esc(info?.developing_patterns?.length?info.developing_patterns.map(human).join(' · '):'No provisional range / expansion flag.')}</p><small>May disappear before close. These are not confirmed yellow flags or entry signals.</small>`;
 $('inspector-activity').innerHTML=`<div class="activity-heading"><span>${esc((c?.price_basis==='captured_trade_receipts'?'Captured receipt contracts':state.metadata.volume_label)||'Accumulated venue volume')} · forming</span><strong>${num(c?.volume,0)} <small>${esc(c?.volume_unit||'unavailable')}</small></strong></div><p class="footnote">${esc(o.volume_baseline_note||'No forming volume available.')}</p><p class="footnote">${esc(c?.volume_basis||'Provider snapshot only.')} · Snapshot ${age(live?.rest_age_s)} old.</p><div class="activity-heading"><span>Forming OI</span><strong>Unavailable</strong></div><p class="footnote">${state.metadata.source==='mt5'?'XM does not expose verified OI in this demo.':'Confirmed OI remains in Closed mode. It is not buying / selling direction.'}</p>`;
}
$('inspect-live').onclick=()=>{inspectorMode='live';selectedStart=null;renderInspector();};
$('inspect-closed').onclick=()=>{inspectorMode='closed';renderInspector();};

function renderInspector() {
  const index = selectedStart == null ? state.candles.length - 1 : state.candles.findIndex(c => c.start_us === selectedStart);
  const c = state.candles[index], f = state.features[index], o = f?.observation || {};
  $("inspect-time").textContent = c ? utc(c.start_us) : "Waiting for data";
  $("ohlc").innerHTML = ["open", "high", "low", "close"].map(k => `<div><span>${k[0].toUpperCase()}</span>${num(c?.[k])}</div>`).join("");
  const metrics = [["Range", num(o.range)], ["Body / range", pct(o.body_ratio)], ["Close location", pct(o.close_location)], ["Prior ATR · 14 bars", num(o.prior_atr14)], ["Range / prior ATR", o.range_to_prior_atr == null ? "—" : `${num(o.range_to_prior_atr)}×`], ["Return", `${num(o.return_bps)} bps`], ["Realized vol · 20 bars", `${num(o.realized_vol20_bps)} bps`], ["Efficiency · 20 bars", num(o.efficiency20)], [state.metadata.volume_unit==='ticks'?"Relative broker tick activity":"Relative venue volume", o.relative_volume20 == null ? "—" : `${num(o.relative_volume20)}×`], ["Bar weighted-price proxy", num(o.rolling20_bar_weighted_price_proxy)]];
  $("metrics").innerHTML = metrics.map(([k,v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
  renderActivityInspector(index,c);
  const definitions={upper_range_rejection:'High exceeded the prior 20-bar high; close returned below it.',lower_range_rejection:'Low exceeded the prior 20-bar low; close returned above it.',close_above_prior_range:'Close finished above the prior 20-bar high.',close_below_prior_range:'Close finished below the prior 20-bar low.',upward_expansion:'Up candle: range ≥ 1.5× prior ATR and body ≥ 70% of range.',downward_expansion:'Down candle: range ≥ 1.5× prior ATR and body ≥ 70% of range.'};
  const flags=f?.interpretation.patterns||[];
  $('event-explanation').innerHTML=flags.length?`<strong>Yellow candle flags</strong>${flags.map(x=>`<p>${esc(definitions[x]||human(x))}</p>`).join('')}<small>Measured/descriptive rules · no predictive confidence</small>`:'<small>No descriptive flag on this candle.</small>';
  $("bar-quality").textContent = f ? `${f.quality.contiguous_prior_bars}/20 prior contiguous bars · Available ${utc(f.available_us)}` : "No verified observations";
  $('inspect-basis').textContent='CONFIRMED · Historical selections affect this inspector only.'+(state.metadata.source==='mt5'?' Broker-session clock mapping estimated; finalization delayed 30s.':'');
  $('inspect-live').setAttribute('aria-pressed','false');$('inspect-closed').setAttribute('aria-pressed','true');
  renderEvidence();
  if(inspectorMode==='live')renderLiveInspector();
}

function renderHorizons() {
  const rows=state?.live?.analysis?.horizons;if(!rows)return;
  $("horizons").innerHTML=rows.map(h=>`<article class="horizon-card"><h3>${esc(human(h.name))}</h3>${h.frames.map(f=>`<div class="horizon-detail"><b>${esc(f.timeframe)} · ${esc(human(f.status))}</b><p>${esc(horizonText(f))}</p><small>Last confirmed close ${esc(utc(f.event_us))}</small></div>`).join('')}</article>`).join('');
}

function renderActivityInspector(index,c){
 const oi=(state.open_interest||[]).find(x=>x.start_us===c?.start_us),rows=state.candles.slice(Math.max(0,index-39),index+1),oiMap=new Map((state.open_interest||[]).map(x=>[x.start_us,x]));
 function bars(values,signed){const valid=values.filter(x=>x!=null),max=Math.max(...valid.map(Math.abs),0);if(!valid.length)return '<span class="activity-unavailable">Unavailable for this view</span>';const base=signed?22:42,scale=signed?20:40;return `<svg viewBox="0 0 240 44" role="img" aria-label="${signed?'OI change':'Volume'} for up to 40 intervals ending at the inspected candle"><line x1="0" x2="240" y1="${base}" y2="${base}" stroke="#354650"/>${values.map((v,i)=>{if(v==null)return '';const h=max?Math.abs(v)/max*scale:0;return `<rect x="${i*240/Math.max(1,values.length)}" y="${v>=0?base-h:base}" width="${Math.max(1,240/Math.max(1,values.length)-1)}" height="${h}" fill="${signed?(v>=0?'#71cbb1':'#ec8d8d'):'#82b8ed'}"/>`;}).join('')}</svg><small>${valid.length}/${values.length} intervals · ${max===0?'All reported values zero':'Independent scale'}</small>`;}
 $('inspector-activity').innerHTML=`<div class="activity-heading"><span>${esc((c?.price_basis==='captured_trade_receipts'?'Captured receipt contracts':state.metadata.volume_label)||'Venue volume')}</span><strong>${num(c?.volume,0)} <small>${state.metadata.volume_unit||'unavailable'}</small></strong></div>${bars(rows.map(x=>x.volume),false)}<div class="activity-heading"><span>Open interest</span><strong>${num(oi?.close,3)}</strong></div><div class="activity-heading"><span>OI change · close − open</span><strong>${num(oi?oi.close-oi.open:null,3)}</strong></div>${bars(rows.map(x=>{const v=oiMap.get(x.start_us);return v?v.close-v.open:null;}),true)}<p class="footnote">${state.metadata.capabilities.open_interest?"OI uses Delta's raw provider units. It measures outstanding positions, not buying or selling direction.":state.metadata.source==='mt5'?'XM tick counts measure quote updates. Executed volume, trade direction, OI and depth are unavailable in this demo.':'This XAUUSD reference feed supplies neither volume nor open interest.'}${oi?' Interval ended '+esc(utc(oi.end_us))+'.':''}</p>`;
}

function renderFlow() {
  const b = state.book, supported=state.metadata.capabilities.order_book;
  $('book-title').textContent=`${state.metadata.source.toUpperCase()} ${state.metadata.symbol} order book`;
  $('book-description').textContent=supported?'Displayed depth in contracts. This is the selected venue only; contract sizes differ between markets.':'Order-book data is unavailable for this reference feed.';
  $('trade-source').textContent=`TRADE TAPE / ${state.metadata.source.toUpperCase()} ${state.metadata.symbol}`;
  const stale = !b || b.age_s > 45 || b.receipt_age_s > 45 || state.offline;
  $("book-status").textContent = b ? stale ? "STALE SNAPSHOT" : "RECENT SNAPSHOT" : supported ? "WAITING" : "UNAVAILABLE";
  $("book-status").className = `badge ${stale ? "stale" : "ok"}`;
  $("book-metrics").innerHTML = [["Spread · USD", num(b?.spread)], ["Top 5 imbalance", num(b?.top5_imbalance, 3)], ["Bid / ask depth", `${num(b?.bid_depth5, 0)} / ${num(b?.ask_depth5, 0)}`]].map(([k,v]) => `<div><span>${k}</span><strong>${v}</strong></div>`).join("");
  for (const side of ["bids", "asks"]) $(side).innerHTML = (b?.[side] || []).slice(0,5).map(row => `<tr><td>${num(row.price)}</td><td>${num(row.size,0)}</td></tr>`).join("");
  $("book-time").textContent = b ? `Book event ${utc(b.event_us)} · age ${age(b.age_s)} · ${human(b.coverage)}. Imbalance is displayed resting size, not buying intent.` : supported ? "No verified book snapshot." : "No depth capability; no substitute venue is displayed.";
  $("trades").innerHTML = state.trades.length ? state.trades.map(e => `<tr><td>${esc(utc(e.event_us).slice(11,19))}</td><td>${num(e.payload.price)}</td><td>${num(e.payload.size,0)}</td><td class="${e.payload.side === "buy" ? "up" : e.payload.side === "sell" ? "down" : ""}">${esc(e.payload.side)}</td></tr>`).join("") : `<tr><td colspan="4">${state.metadata.capabilities.trades?'Waiting for trade observations.':'Trade tape unavailable for this feed.'}</td></tr>`;
  $("trade-note").textContent = state.trade_coverage + (state.trades.length ? ` Latest event ${utc(state.trades[0].event_us)}.` : "");
}

function renderLevels() {
  $("level-list").innerHTML = state.levels.length ? state.levels.map(l => `<div class="level-item"><div>${esc(l.label)}<small>${esc(l.timeframe)} · ${esc(l.type)} · ${num(l.lower)}–${num(l.upper)}</small><small>Closed-price distance: ${num(l.distance_to_zone)} USD</small></div><button data-archive="${esc(l.id)}" aria-label="Archive ${esc(l.label)}">Archive</button></div>`).join("") : '<p class="footnote">No manual zones. Continuous observation remains active.</p>';
}

function renderHealth() {
  const c=state.clock;
  $('clock-health').textContent=c?`Collector UTC: ${c.status}. ${c.host_offset_s!=null?`Host correction ${num(c.host_offset_s,3)}s; last independent check ${age(c.age_s)} ago; estimated uncertainty ${num(c.calibration?.uncertainty_s,3)}s. `:''}${c.error||''} Original host receipt times and clock calibrations are journaled; existing history was not retimed.`:'Collector UTC check unavailable.';
  $("feed-health").innerHTML = state.health.map(h => `<div class="feed"><span class="status ${esc(h.status)}">${esc(human(h.status).toUpperCase())}</span><strong>${esc(h.instrument)} / ${esc(h.channel)}</strong><small>Market ${age(h.event_age_s)} · received ${age(h.receipt_age_s)}</small>${h.error ? `<small>${esc(h.error)}</small>` : ""}</div>`).join("");
  $("issues").innerHTML = state.issues.length ? state.issues.map(i => `<li>${esc(utc(i.received_us))} · ${esc(i.instrument||i.source)} / ${esc(i.channel)} · ${esc(i.reason)}</li>`).join("") : "<li>No recorded quality errors. This does not establish complete historical coverage.</li>";
}

function drawChart() { ChartDesk.render(state, selectedStart); }
function changeMarket() { if(/[st]$/.test(frame)&&!$('instrument').value.startsWith('delta:')){frame='1m';$('timeframe-select').value=frame;}inspectorMode='live';window.EntryDesk?.clear();selectedStart=null; state=null;mtlProjection=null;mtlKey='';mtlFocus=null;mtlPending='';mtlReadAt=0;mtlGeneration++;chartArchive=null;chartPinned=false;historyBootstrapped='';chartHistoryBusy=false;chartHistoryGeneration++;chartHistoryCursor=null;historyExhausted=false;historyRetryAt=0;$('load-older').disabled=false;$('jump-chart').disabled=false;$('clear-history').hidden=true;$('chart-history-note').textContent='History pages load on demand · provider coverage varies';$('chart-live-quote').textContent='Waiting for market data';$('chart-countdown').textContent='';window.QuantDesk?.context(null);ChartDesk.reset();resetHistory();return poll(); }
function setFrame(value){if(/[st]$/.test(value)&&!$('instrument').value.startsWith('delta:'))value='1m';frame=value;$('timeframe-select').value=value;document.querySelectorAll('[data-frame]').forEach(b=>b.classList.toggle('active',b.dataset.frame===value));return changeMarket();}
document.querySelectorAll('[data-frame]').forEach(button=>button.addEventListener('click',()=>setFrame(button.dataset.frame)));
$('timeframe-select').addEventListener('change',()=>setFrame($('timeframe-select').value));
$("instrument").addEventListener("change",changeMarket);
$("candle-select").addEventListener("change",()=>{inspectorMode="closed";selectedStart=Number($("candle-select").value);renderInspector();drawChart();});
$("reset-view").addEventListener("click",()=>{inspectorMode="live";selectedStart=null;if(chartPinned){$('clear-history').click();return;}ChartDesk.latest();if(state)render();});
ChartDesk.init({older:()=>loadChartHistory(0,true),inspect:start=>{if(!state?.candles.some(c=>c.start_us===start))return;inspectorMode="closed";selectedStart=start;$("candle-select").value=String(start);renderInspector();}, refresh,setFrame,analyse:analyseLeg,thesis:d=>window.EntryDesk?.fromDrawing(d)});

async function analyseLeg(identifier=null){
 if(!state||state.analysis_frame)return;if(identifier)mtlFocus=identifier;
 const leg=state.drawings.find(d=>d.kind==='leg'&&d.id===mtlFocus)||state.drawings.find(d=>d.kind==='leg');
 if(!leg){mtlFocus=null;return;}const key=leg.id+'/'+leg.created_us;
 if(mtlKey===key&&mtlProjection){state.methodology=mtlProjection;ChartDesk.render(state);if(Date.now()-mtlReadAt<60000)return;}
 if(mtlPending===key)return;const generation=++mtlGeneration,market=state.instrument;mtlPending=key;
 if(mtlKey!==key){state.methodology=null;ChartDesk.render(state);}
 try{const response=await fetch(`/api/methodology?instrument=${encodeURIComponent(market)}&leg_id=${encodeURIComponent(leg.id)}`);if(!response.ok)throw Error('Leg analysis unavailable. Check saved leg and data health.');const result=await response.json();if(generation!==mtlGeneration||state?.instrument!==market)return;
  if(!state.drawings.some(d=>d.id===leg.id&&d.created_us===leg.created_us))return;
  mtlKey=key;mtlReadAt=Date.now();mtlProjection=result;state.methodology=result;ChartDesk.render(state);renderDesk();
 }catch(error){if(generation===mtlGeneration&&state?.instrument===market){mtlReadAt=Date.now();mtlKey=key;mtlProjection={zones:[],leg_id:leg.id,message:error.message};state.methodology=mtlProjection;ChartDesk.render(state);}}
 finally{if(generation===mtlGeneration)mtlPending='';}
}

async function loadChartHistory(around=0,automatic=false,bootstrap=false,retryEdge=null){
 if(!state||chartHistoryBusy||automatic&&!bootstrap&&(historyExhausted||Date.now()<historyRetryAt))return;historyRetryAt=Date.now()+250;
 const market=state.instrument,currentFrame=frame,generation=chartHistoryGeneration,edge=retryEdge??chartHistoryCursor??state.candles[0]?.start_us??0,hadBars=state.candles.length;let retrySame=false,pageDelay=250;
 chartHistoryBusy=true;$('load-older').disabled=true;$('jump-chart').disabled=true;$('chart-history-note').textContent=state.metadata.source==='mt5'?'Requesting a bounded broker history page, then reading the archive…':'Loading a history page from the archive / provider…';
 try{const response=await fetch(`/api/chart-history?instrument=${encodeURIComponent(market)}&timeframe=${encodeURIComponent(currentFrame)}&${around?'around='+around:'before='+edge}&limit=${/[st]$/.test(currentFrame)?300:600}`);if(!response.ok)throw Error('History request failed');const page=await response.json();pageDelay=page.load_delay_ms??250;historyRetryAt=Date.now()+pageDelay;if(generation!==chartHistoryGeneration||!state||state.instrument!==market)return;retrySame=['busy','timeout','error'].includes(page.provider_history?.status);if(!retrySame)chartHistoryCursor=page.next_before;historyExhausted=!page.next_before&&!retrySame;if(!page.candles.length){$('chart-history-note').textContent=page.provider_history?.message|| (page.next_before?'Incomplete periods omitted; continue loading older history.':'End of currently available provider / archive history.');return;}
  const windowed=around||state.candles.length+page.candles.length>10000;chartPinned=!!around&&!bootstrap||!!windowed&&!bootstrap;chartArchive=ChartMath.merge(windowed?{}:state,page,10000);state.chart_pinned=chartPinned;if(!windowed)chartArchive=ChartMath.merge(chartArchive,{candles:state.candles.slice(-600),features:state.features.slice(-600),open_interest:state.open_interest.slice(-600)},10000);Object.assign(state,chartArchive);if(page.flow)ChartDesk.flow(page.flow);render();if(bootstrap||!hadBars){ChartDesk.latest();}if(state.instrument.startsWith('delta:')&&!/[st]$/.test(frame)&&($('activity-select').value==='flow'||$('candle-style').value==='footprint')){fetch('/api/order-flow?instrument='+encodeURIComponent(market)+'&timeframe='+currentFrame+'&before='+edge+'&limit=600').then(r=>r.ok?r.json():null).then(f=>{if(f&&generation===chartHistoryGeneration&&state?.instrument===market)ChartDesk.flow(f);}).catch(()=>{});}$('clear-history').hidden=false;$('chart-history-note').textContent=`${state.candles.length}/10,000 browser-window bars · ${page.sources.join(' + ')}${page.provider_history?' · provider '+page.provider_history.status:''} · final stored revisions, not replay`;
  if(!bootstrap&&(!automatic||windowed))ChartDesk.jump(around||Math.max(page.candles[0].start_us,edge-1));
 }catch(e){if(generation===chartHistoryGeneration)$('chart-history-note').textContent=e.message;}finally{if(generation===chartHistoryGeneration){chartHistoryBusy=false;if(retrySame)historyRetryAt=Date.now()+10000;$('load-older').disabled=false;$('jump-chart').disabled=false;if(!historyExhausted&&(retrySame||!pagePendingBootstrap()||ChartDesk.needsHistory()))setTimeout(()=>{if(generation===chartHistoryGeneration)loadChartHistory(retrySame?around:0,true,retrySame&&bootstrap,retrySame?edge:null);},retrySame?10500:pageDelay+50);}}
}
function pagePendingBootstrap(){return (state?.candles.length||0)>=20;}
$('load-older').onclick=()=>loadChartHistory();
$('clear-history').onclick=async()=>{chartArchive=null;chartPinned=false;if(state)state.chart_pinned=false;chartHistoryGeneration++;chartHistoryBusy=false;chartHistoryCursor=null;historyExhausted=false;historyRetryAt=Date.now()+3000;$('load-older').disabled=false;$('jump-chart').disabled=false;$('clear-history').hidden=true;await refresh();ChartDesk.latest();$('chart-history-note').textContent='Extra history released · live view';};
$('jump-chart').onclick=()=>{const value=$('jump-date').value,target=value?Date.parse(value+'Z')*1000:NaN;if(!Number.isFinite(target)||target<=0||target>state?.server_us){$('chart-history-note').textContent='Choose a past UTC date and time.';return;}loadChartHistory(target);};

$("level-form").addEventListener("submit",async event=>{
  event.preventDefault();const form=event.currentTarget, data=Object.fromEntries(new FormData(form));
  data.lower=Number(data.lower);data.upper=Number(data.upper);data.instrument=$("instrument").value;
  if(data.lower>data.upper){$("form-message").textContent="Lower bound must not exceed upper bound.";return;}
  const button=form.querySelector('button[type="submit"]');button.disabled=true;
  try{const r=await fetch('/api/levels',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});if(!r.ok)throw new Error('Unable to save zone. Check inputs and local service.');form.reset();$("form-message").textContent="Zone saved. Its predictive value remains untested.";await refresh();}catch(e){$("form-message").textContent=e.message;}finally{button.disabled=false;}
});
$("level-list").addEventListener("click",async event=>{const id=event.target.dataset.archive;if(!id)return;try{const r=await fetch(`/api/levels/${encodeURIComponent(id)}/archive`,{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});if(!r.ok)throw new Error('Archive failed');await refresh();}catch(e){$("form-message").textContent=e.message;}});
setInterval(()=>{renderLive();const now=Date.now()+serverOffset;$("clock").textContent=window.ChartClock.format(now*1000);if(lastSuccess&&Date.now()-lastSuccess>15000){$("connection").textContent='RECONNECTING';$("connection").className='badge error';$("banner").textContent=(navigator.onLine===false?'Network is offline. Live data will resume after reconnection.':waitingAfterResume()?'Refreshing live data after returning to the tab. Displayed observations may be stale.':liveTransportState?.status?'Gateway/API returned HTTP '+liveTransportState.status+'. Retrying automatically; observations may be stale.':'No server response for 15 seconds. Retrying automatically; observations may be stale.');$("banner").classList.toggle('bad',!waitingAfterResume());}},1000);
let contextPollTimer=null, contextPollGeneration=0;
async function poll(){
  clearTimeout(contextPollTimer);
  const generation=++contextPollGeneration;
  await refresh();
  if(generation===contextPollGeneration)contextPollTimer=setTimeout(poll,5000);
}
function resumeWorkspace(){
  if(workspaceHidden())return;
  if(Date.now()-resumedAt<1000&&contextPollTimer!==null)return;
  resumedAt=Date.now();liveTransportState=null;
  poll();window.QuantDesk?.refresh();
}
poll();
window.addEventListener('online',resumeWorkspace);document.addEventListener('visibilitychange',resumeWorkspace);

function renderDesk(){
 const o=state.latest?.observation||{},q=state.quote;
 $("market-brief").innerHTML=[["20-bar direction",human(state.latest?.interpretation.state)],["Range / prior ATR",o.range_to_prior_atr==null?'Warming up':`${num(o.range_to_prior_atr)}×`],["Displayed spread",q?`${num(q.ask-q.bid)} USD · ${age((state.server_us-q.event_us)/1e6)} old`:"Unavailable"],["Chart coverage",`${state.candles.length} bars${state.view?.derived?` · from ${state.view.base} · ${state.view.omitted_intervals} incomplete periods omitted`:' · native capture'}`]].map(([k,v])=>`<div><small>${esc(k)}</small><strong>${esc(v)}</strong></div>`).join('');
 const p=state.paper;if(!p)return;
 $('active-count').textContent=p.items.length;
 $("paper-status").innerHTML=Object.entries(p.status).map(([f,v])=>`<div><b>${esc(f)}</b><span>${esc(v)}</span></div>`).join('');
 $("paper-signals").innerHTML=p.items.length?p.items.slice(0,12).map(x=>`<article class="signal-card ${x.direction}"><div class="section-heading"><b>${esc(x.direction.toUpperCase())} · ${esc(x.timeframe)}</b><span class="badge">${esc(human(x.status))}</span></div><p>${esc(human(x.strategy))} · ${esc(utc(x.created_us))}</p><div class="signal-prices"><div><small>Entry band</small><strong>${num(x.entry_lower)}–${num(x.entry_upper)}</strong></div><div><small>Stop</small><strong>${num(x.stop)}</strong></div><div><small>Target</small><strong>${num(x.target)}</strong></div></div><p>${esc(x.reason)}</p><small>Planned ${num(x.planned_reward_risk)}R · ${x.entry?`Paper entry ${num(x.entry)}`:"No paper entry yet"}${x.gross_r!=null?` · Gross ${num(x.gross_r)}R`:""}</small><button data-plan="${esc(x.id)}">Show on chart</button></article>`).join(''):p.enabled?'<div class="no-signals"><strong>Waiting for an eligible live setup</strong><p>History does not generate live alerts. The engine watches each timeframe independently and can remain flat.</p></div>':'<div class="no-signals"><strong>Observation and research capture active</strong><p>Paper signals are disabled for this market until its rules, tick sizes and costs are evaluated separately.</p></div>';
 $("paper-costs").textContent=p.costs;
 $("drawing-list").innerHTML=state.drawings?.length?state.drawings.map(d=>`<button data-drawing="${esc(d.id)}">${esc(d.label)} <small>${esc(d.kind)} · ${esc(d.timeframe)}</small></button>`).join(''):'<p class="footnote">Use Level, Trend or Zone above the chart. Drawings are saved across restarts.</p>';
 $("mtl-status").textContent=state.methodology?`${state.methodology.zones.length} MTL zones${state.methodology.hidden_count?` · ${state.methodology.hidden_count} hidden`:''}${state.methodology.truncated_count?` · ${state.methodology.truncated_count} older zones omitted`:''}. ${state.methodology.message}`:'Draw an A–B leg to inspect MTL gap zones, midpoint, C1 and C2. These are contextual annotations.';
}
$("drawing-list").addEventListener('click',e=>{const b=e.target.closest('[data-drawing]');if(b)ChartDesk.select(b.dataset.drawing);});
$("paper-signals").addEventListener('click',e=>{const b=e.target.closest('[data-plan]');if(b)ChartDesk.plan(b.dataset.plan);});
let historyRows=[],historyCursor=null,historyRequest=0;
function resetHistory(){historyRows=[];historyCursor=null;historyRequest++;$('history-items').replaceChildren();$('history-more').hidden=true;if($('signal-history').open)loadHistory();}
async function loadHistory(older=false){const id=++historyRequest,market=$('instrument').value;$('history-message').textContent='Loading history…';$('history-more').disabled=true;try{const response=await fetch(`/api/paper-history?instrument=${encodeURIComponent(market)}&before=${older?historyCursor||0:0}&status=${encodeURIComponent($('history-filter').value)}`);if(!response.ok)throw Error('History could not be loaded');const result=await response.json();if(id!==historyRequest)return;historyRows=older?[...historyRows,...result.items]:result.items;historyCursor=result.next_cursor;renderHistory();}catch(e){if(id===historyRequest)$('history-message').textContent=e.message;}finally{if(id===historyRequest)$('history-more').disabled=false;}}
function renderHistory(){const search=$('history-search').value.toLowerCase().trim(),rows=historyRows.filter(x=>[x.timeframe,x.direction,x.strategy,x.status,x.reason,utc(x.created_us)].join(' ').toLowerCase().includes(search));$('history-message').textContent=`${rows.length} shown / ${historyRows.length} loaded · Most recently updated first · Gross R excludes fees and funding.`;$('history-more').hidden=historyCursor==null;$('history-items').innerHTML=rows.length?`<table><thead><tr><th>Created / setup</th><th>Status</th><th>Entry / stop / target</th><th>Gross R</th><th>Outcome / reason</th><th></th></tr></thead><tbody>${rows.map(x=>`<tr><td>${esc(utc(x.created_us))}<small>${esc(x.direction)} · ${esc(x.timeframe)} · ${esc(human(x.strategy))}</small></td><td><span class="badge">${esc(human(x.status))}</span></td><td>${x.entry==null?'No entry':num(x.entry)}<small>SL ${num(x.stop)} · TP ${num(x.target)}</small></td><td>${num(x.gross_r)}</td><td>${esc(x.reason)}</td><td><button data-history-plan="${esc(x.id)}">Chart</button></td></tr>`).join('')}</tbody></table>`:'<p class="footnote">No historical plans match this view.</p>';}
$('signal-history').addEventListener('toggle',()=>{if($('signal-history').open)loadHistory();});
$('history-filter').onchange=()=>loadHistory();$('history-refresh').onclick=()=>loadHistory();$('history-more').onclick=()=>loadHistory(true);$('history-search').oninput=renderHistory;
$('history-items').onclick=e=>{const b=e.target.closest('[data-history-plan]');if(b){const p=historyRows.find(x=>x.id===b.dataset.historyPlan);if(p)ChartDesk.plan(p.id,p);}};
let researchReport=null;
function renderResearch(){
 if(!state||!researchReport)return;const r=researchReport;
 const results=(r.results||[]).filter(x=>x.instrument===state.instrument&&x.partition==='holdout_diagnostic'&&x.cost_bps===3);
 if(!results.length){$('research-report').textContent=`No historical evaluation is available for ${state.metadata.symbol}. Results from other markets are not transferred to this market.`;return;}
 $('research-report').innerHTML=`<p class="footnote">${esc(r.mode)} - ${esc(r.status)} - Created ${esc(utc(r.created_us))}. Final diagnostic partition at an assumed 3 bps round-trip cost, not verified account fees.</p><div class="research-table"><table><thead><tr><th>Market / frame / rule</th><th>Trades</th><th>Mean net R</th><th>Win rate</th></tr></thead><tbody>${results.map(x=>`<tr><td>${esc(x.instrument)} / ${esc(x.timeframe)} / ${esc(human(x.strategy))}</td><td>${x.trades}</td><td>${num(x.mean_net_r)}</td><td>${pct(x.win_rate)}</td></tr>`).join('')}</tbody></table></div><p class="footnote">${esc((r.limitations||[]).join(' '))}</p>`;
}
fetch('/api/research').then(r=>r.json()).then(r=>{researchReport=r;renderResearch();}).catch(()=>{$('research-report').textContent='Research report unavailable.';});

window.addEventListener('chart-clock-change',()=>{if(state)render();const label=document.getElementById('chart-clock-label');if(label)label.textContent=window.ChartClock.label();});
const clockLabel=document.getElementById('chart-clock-label');if(clockLabel)clockLabel.textContent=window.ChartClock.label();
