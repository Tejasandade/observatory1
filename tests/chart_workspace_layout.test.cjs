const test = require('node:test');
const assert = require('node:assert/strict');
const {environment} = require('./chart_ui_adapter.cjs');

function setup(stored){
  const e=environment(),{document:d,context:c}=e;
  d.body.innerHTML='<section id="workspace"><section class="chart-panel"><div class="toolbar"><select id="instrument"><option value="delta:PAXGUSD">PAXGUSD</option><option value="delta:BTCUSD">BTCUSD</option></select><select id="timeframe-select"><option value="5m">5m</option><option value="15m">15m</option><option value="1h">1h</option></select><button id="quant-open">Quant</button><button id="toggle-inspector">Inspector</button><details class="workbench-menu" id="chart-display-menu"><summary>Display</summary><div class="display-settings"><input type="checkbox" id="show-ema"><select id="candle-style"><option value="standard">Standard</option><option value="footprint">Footprint</option></select></div></details></div><div id="chart"></div></section></section>';
  if(stored)c.localStorage.setItem('observatory-chart-grid-v1',stored);
  const get=id=>d.getElementById(id),streams=[],requests=[],opened=[],rows=[{start_us:60e6,end_us:120e6,open:100,high:105,low:99,close:103,volume:10}];
  let settings={structure:{bos:false}},quant={enabled:true,style:'path'},replay=false,viewport={from:60,to:120};
  c.ChartDesk={settings:()=>settings,restoreSettings:v=>{settings=v;},replay:{active:()=>replay},viewport:value=>value?(viewport=value):viewport};
  c.QuantDesk={settings:()=>quant,restoreSettings:v=>{quant=v;},isOpen:()=>true,close:()=>{throw Error('The shared Quant panel was closed');}};
  c.DeskPanels={open:(_,source)=>opened.push([get('instrument').value,get('timeframe-select').value,source])};
  c.setFrame=async frame=>{
    get('timeframe-select').value=frame;
    const instrument=get('instrument').value;
    requests.push([instrument,frame]);
    c.ChartGrid.changed({instrument,timeframe:frame});
  };
  c.CompanionTools={mount:()=>({paint(){},changed(){},configure(){},reset(){},destroy(){}})};
  c.ChartFlow={candleStyle(){},activity:()=>({set(){},show(){},destroy(){}})};
  c.ChartLive={bars:b=>b,sync:(s,o,b)=>s.setData(b),legend:()=> 'close',countdown:()=> '10s',priceFresh:()=>true};
  c.LiveTransport={connect:o=>{streams.push(o);return {close(){o.closed=true;}};}};
  c.fetch=async(url,opts)=>{
    e.requests.push({url,opts});
    const p=new URL('http://unit.test'+url).searchParams,instrument=p.get('instrument'),timeframe=p.get('timeframe');
    return {ok:true,json:async()=>({instrument,timeframe,server_us:120e6,candles:rows,flow:{bars:[]},drawings:[],metadata:{symbol:instrument.split(':')[1],source:'delta',capabilities:{volume:true}},live:{instrument,timeframe,server_us:120e6},delivery:{live_transport:'poll'}})};
  };
  e.load('chart-math');e.load('chart-grid');
  const initial=c.ChartGrid.initialConfig();
  if(initial){get('instrument').value=initial.market;get('timeframe-select').value=initial.frame;}
  c.ChartGrid.changed({instrument:get('instrument').value,timeframe:get('timeframe-select').value});
  e.load('chart-workspace-layout');
  return {...e,get,streams,requests,opened,rows,play:()=>{replay=true;},quant:value=>{quant=value;},settings:value=>{settings=value;}};
}

test('every tile uses the original full toolbar, display menu and Quant button',async()=>{
  const e=setup(),c=e.context,primary=e.document.querySelector('.chart-panel'),quantButton=e.get('quant-open'),display=e.get('chart-display-menu');
  c.ChartGrid.setLayout(3);await e.flush();
  const [first,second,third]=c.ChartGrid.ordered();
  const labels=()=>e.document.querySelectorAll('.workspace-chart-tab').map(tab=>tab.textContent);
  const originalLabels=labels();
  display.open=true;
  assert.equal(await c.ChartWorkspaceLayout.select(second),true);
  assert.deepEqual(Array.from(c.ChartGrid.ordered()),[second,first,third]);
  assert.deepEqual(labels(),originalLabels);
  assert.equal(c.ChartWorkspaceLayout.active(),primary);
  assert.equal(c.ChartWorkspaceLayout.snapshot().selected,1);
  assert.equal(e.get('quant-open'),quantButton);
  assert.equal(e.get('chart-display-menu'),display);
  assert.equal(display.open,false);
  assert.equal(c.ChartFocus,e.get('chart'));
  e.emit(e.document.body,'keydown',{altKey:true,key:'3'});await e.flush();
  assert.equal(c.ChartWorkspaceLayout.snapshot().selected,2);
  assert.equal(e.document.activeElement,e.document.querySelectorAll('.workspace-chart-tab')[2]);
});

test('Signals uses the full Analysis panel and opens a market on the selected tile',async()=>{
  const e=setup(),c=e.context,d=e.document;
  c.ChartGrid.setLayout(2);await e.flush();
  await c.ChartWorkspaceLayout.select(c.ChartGrid.ordered()[1]);
  const signals=d.createElement('button');signals.id='desk-paper-icon';d.body.append(signals);
  e.emit(signals,'pointerdown');
  assert.equal(c.ChartWorkspaceLayout.snapshot().selected,1);
  await c.ChartWorkspaceLayout.showSignal('delta:BTCUSD','15m');
  c.ChartWorkspaceLayout.openAnalysis(signals);
  assert.equal(c.ChartWorkspaceLayout.snapshot().selected,1);
  assert.deepEqual(e.opened,[['delta:BTCUSD','15m',signals]]);
  assert.equal(c.ChartGrid.snapshot().panes[0].market,'delta:PAXGUSD');
  assert.equal(c.ChartGrid.snapshot().panes[0].frame,'5m');
});

test('display, structure and Quant settings survive tile swaps and browser reload',async()=>{
  const e=setup(),c=e.context;
  c.ChartGrid.setLayout(2);await e.flush();
  e.get('show-ema').checked=true;e.quant({enabled:true,style:'range'});e.settings({structure:{bos:true}});
  await c.ChartWorkspaceLayout.select(c.ChartGrid.ordered()[1]);
  assert.equal(e.get('show-ema').checked,false);
  e.get('candle-style').value='footprint';e.quant({enabled:false,style:'scenarios'});
  await c.ChartWorkspaceLayout.select(c.ChartGrid.ordered()[0]);
  assert.equal(e.get('show-ema').checked,true);
  assert.equal(e.get('candle-style').value,'standard');
  assert.equal(c.QuantDesk.settings().style,'range');
  assert.equal(c.ChartDesk.settings().structure.bos,true);
  await c.ChartWorkspaceLayout.select(c.ChartGrid.ordered()[1]);
  assert.equal(e.get('candle-style').value,'footprint');
  assert.equal(c.QuantDesk.settings().enabled,false);
  const reloaded=setup(c.localStorage.getItem('observatory-chart-grid-v1'));
  assert.equal(reloaded.context.ChartWorkspaceLayout.snapshot().selected,1);
  assert.equal(reloaded.get('candle-style').value,'footprint');
  assert.equal(reloaded.context.QuantDesk.settings().style,'scenarios');
});

test('restoring a preset puts its saved selected market in the full workbench',async()=>{
  const e=setup(),c=e.context;
  await c.ChartGrid.restore({selected:1,panes:[{market:'delta:PAXGUSD',frame:'5m'},{market:'delta:BTCUSD',frame:'1h'}]});
  c.ChartWorkspaceLayout.restore({mode:'tabs',selected:1});
  assert.equal(e.get('instrument').value,'delta:BTCUSD');
  assert.equal(e.get('timeframe-select').value,'1h');
  assert.equal(c.ChartWorkspaceLayout.snapshot().selected,1);
  assert.equal(c.ChartWorkspaceLayout.visible(c.ChartGrid.ordered()[0]),false);
  assert.equal(c.ChartWorkspaceLayout.visible(c.ChartGrid.ordered()[1]),true);
});

test('closing an inactive tile releases its subscription and replay guards the selected tile',async()=>{
  const e=setup(),c=e.context;
  c.ChartGrid.setLayout(4);await e.flush();
  const middle=c.ChartGrid.ordered()[2];
  c.ChartGrid.close(middle);
  c.ChartGrid.setLayout(4);await e.flush();
  assert.equal(e.streams[1].closed,true);
  assert.equal(new Set(c.ChartGrid.ordered().map(panel=>panel.id)).size,4);
  e.play();
  assert.equal(await c.ChartWorkspaceLayout.select(c.ChartGrid.ordered()[1]),false);
  assert.equal(c.ChartWorkspaceLayout.snapshot().selected,0);
  assert.match(e.document.querySelector('.workspace-switch-status').textContent,/Return to live/);
});
