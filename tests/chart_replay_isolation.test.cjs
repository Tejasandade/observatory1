// Exercise the actual chart controller against in-memory chart/DOM adapters.
// No browser, server, account session or saved drawing is touched.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const elements=new Map(),requests=[],liquidity=[],zoneStates=[],seriesList=[];
function element(id='') {
 const classes=new Set(),children=[],listeners={};
 const n={id,children,listeners,value:'',checked:false,disabled:false,hidden:false,dataset:{},style:{},options:[],
  classList:{add:k=>classes.add(k),remove:k=>classes.delete(k),contains:k=>classes.has(k),toggle(k,v){v=v??!classes.has(k);v?classes.add(k):classes.delete(k);return v;}},
  append(...xs){children.push(...xs);},replaceChildren(...xs){children.splice(0,children.length,...xs);},
  querySelector:s=>node(id+':'+s),querySelectorAll:()=>[],setAttribute(){},getBoundingClientRect:()=>({left:0,top:0,width:600,height:300}),
  addEventListener(k,fn){(listeners[k]??=[]).push(fn);},hasPointerCapture:()=>false,scrollIntoView(){},
  click(){this.onclick?.();for(const fn of listeners.click||[])fn({});}};
 return n;
}
function node(id){if(!elements.has(id))elements.set(id,element(id));return elements.get(id);}
const tool=node('horizontal-tool');tool.dataset.tool='horizontal';
const document={getElementById:node,createElement:()=>element(),createTextNode:text=>({text}),
 querySelector:()=>tool,querySelectorAll:s=>s==='[data-tool]'?[tool]:[],addEventListener(){}};
const scale={applyOptions(){},width:()=>0};
let visible={from:0,to:20};
const time={options:()=>({barSpacing:9}),width:()=>600,timeToCoordinate:t=>t,
 coordinateToLogical:x=>x,logicalToCoordinate:x=>x,getVisibleLogicalRange:()=>visible,
 setVisibleLogicalRange:r=>visible=r,getVisibleRange:()=>({from:1,to:2}),setVisibleRange(){},subscribeVisibleLogicalRangeChange(){}};
const pane={getHeight:()=>300,getHTMLElement:()=>node('chart'),setHeight(){},setPreserveEmptyPane(){}};
const chart={applyOptions(){},timeScale:()=>time,priceScale:()=>scale,panes:()=>[pane,pane],
 addSeries(){const s={rows:[],setData(rows){this.rows=rows;},applyOptions(){},priceScale:()=>scale,
  priceToCoordinate:p=>200-p,coordinateToPrice:y=>200-y,attachPrimitive(p){this.primitive=p;p.attached({requestUpdate(){}});}};seriesList.push(s);return s;},
 subscribeClick(fn){this.onClick=fn;},subscribeCrosshairMove(){},removeSeries(){}};
const noOp=()=>{};
const context={window:null,document,localStorage:{getItem:()=>null,setItem:noOp},structuredClone,performance,crypto,
 matchMedia:()=>({matches:false,addEventListener:noOp}),
 ResizeObserver:class {observe(){}},requestAnimationFrame:fn=>fn(),
 fetch:async (...args)=>{requests.push(args);throw Error('Unexpected server write');},
 LightweightCharts:{createChart:()=>chart,CrosshairMode:{Normal:0},createSeriesMarkers:()=>({setMarkers:noOp})},
 ChartAppearance:{palette:()=>({gold:'#d2b47b',blue:'#82b8ed',green:'#71cbb1',red:'#ec8d8d'}),register:noOp,resolve:v=>v,values:()=>({background:'#11191e'})},
 ChartZones:{init:noOp,render:s=>zoneStates.push(s),clearSelection:noOp,hasSelection:()=>false},
 ChartMath:{mergeFlow:(a,b)=>b||a,ema:()=>[]},
 ChartFlow:{activity:()=>({set:noOp,show:noOp,destroy:noOp}),candleStyle:noOp},
 ChartTools:{count:()=>1,kinds:new Set(),snap:p=>p},
 ChartLive:{bars:bars=>bars,sync:(s,old,bars)=>s.setData(bars),legend:b=>String(b?.close)},
 ChartLiquidity:{paint:(...args)=>liquidity.push(args)},addEventListener:noOp};
context.window=context;vm.createContext(context);
vm.runInContext(fs.readFileSync('gold_observatory/static/chart-desk.js','utf8'),context);
const desk=context.ChartDesk;
desk.init({inspect(){throw Error('Replay invoked the live inspector');},older(){throw Error('Replay loaded live history');}});
node('fib-levels').value='0,0.5,1';node('drawing-color').value='#d2b47b';
const bar=(n,close)=>({start_us:n*60e6,end_us:(n+1)*60e6,open:100,high:110,low:90,close,volume:100});
const live={instrument:'delta:PAXGUSD',timeframe:'1m',candles:[bar(1,101),bar(2,102)],
 product:{tick_size:.1},metadata:{symbol:'PAXGUSD',asset_class:'crypto',ruler_size:1,volume_unit:'contracts',capabilities:{volume:true,open_interest:true}},
 features:[],drawings:[{id:'live-level',label:'Live level',kind:'horizontal',anchors:[{time_us:60e6,price:99}],color:'#d2b47b',all_frames:true}],
 flow:{bars:[{start_us:120e6}],gaps:[]},latest:{future:true},methodology:{zones:[{future:true}]},paper:{items:[{future:true}]},open_interest:[{future:true}]};
desk.render(live);
node('candle-style').value='footprint';node('activity-select').value='flow';
const revealed={...live,candles:[bar(1,101)]};
assert.equal(desk.replay.start(revealed,{}),true);
const replay=zoneStates.at(-1);
assert.equal(seriesList[0].rows.length,1);
for(const k of ['live','flow','methodology','daily_reference','latest','entry_assistant'])assert.equal(replay[k],null);
for(const k of ['levels','features','open_interest'])assert.equal(replay[k].length,0);
assert.equal(replay.drawings.length,1);assert.equal(replay.drawings[0].id,'replay-copy-live-level');
assert.notEqual(replay.drawings[0],live.drawings[0]);
assert.equal(replay.paper.items.length,0);
assert.equal(node('activity-select').value,'flow');assert.equal(node('activity-select').disabled,false);
assert.equal(node('candle-style').value,'footprint');

// Cached live books cannot draw behind a historical price surface.
seriesList[0].primitive.paneViews()[0].renderer().draw({useMediaCoordinateSpace:fn=>fn({context:{},mediaSize:{width:600,height:300}})});
assert.equal(liquidity.length,0);
desk.live({...live,forming:bar(3,150)});desk.flow(live.flow);
assert.equal(seriesList[0].rows.length,1);

// A replay annotation is editable/removable without a live drawing write.
tool.click();
for(const fn of node('chart').listeners.pointerup||[])fn({button:0,clientX:0,clientY:100,preventDefault(){}});
assert.equal(requests.length,0);assert.equal(live.drawings.length,1);
assert.equal(node('chart-object-items').children.length,2);
assert.match(node('drawing-hint').textContent,/Replay annotation/);
assert.equal(node('use-drawing-thesis').disabled,true);
node('delete-drawing').click();assert.equal(node('chart-object-items').children.length,1);assert.equal(requests.length,0);

// A newer live snapshot waits off-screen, then replaces the replay surface.
const updated={...live,candles:[...live.candles,bar(3,103)]};desk.render(updated);
assert.equal(seriesList[0].rows.length,1);
desk.replay.exit();
assert.equal(desk.replay.active(),false);assert.equal(seriesList[0].rows.length,3);
assert.equal(node('candle-style').value,'footprint');assert.equal(node('activity-select').value,'flow');
assert.equal(node('chart-object-items').children.length,1);assert.equal(live.drawings[0].id,'live-level');assert.equal(requests.length,0);
console.log('Chart replay copies levels, preserves style/activity, hides future overlays, isolates drawing writes and restores the live surface.');
