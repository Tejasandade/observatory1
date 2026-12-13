const assert=require('node:assert/strict'),{environment}=require('./chart_ui_adapter.cjs');
(async()=>{
 const e=environment(),{document,context:c}=e;document.body.innerHTML='<section id="workspace"><section class="chart-panel"></section></section><select id="instrument"><option value="delta:PAXGUSD">PAXGUSD</option><option value="delta:BTCUSD">BTCUSD</option></select><select id="timeframe-select"><option>1m</option><option>15m</option><option>4h</option></select>';
 e.load('chart-math');let toolsClosed=0,records=0;const bars=[{start_us:60e6,end_us:120e6,open:100,high:105,low:99,close:103,volume:10}];
 c.CompanionTools={mount:()=>({paint(){},changed(){},reset(){},destroy(){toolsClosed++;}})};
 c.ChartFlow={candleStyle(){},activity:()=>({set(){},show(){},destroy(){}})};c.ChartLive={bars:b=>b,sync:(s,o,b)=>s.setData(b.map(c=>({...c,time:c.start_us/1e6}))),legend:()=> 'last close',countdown:()=> '10s',priceFresh:()=>true};c.LiveTransport={connect:()=>({close(){}})};
 c.fetch=async url=>{records++;const params=new URL('http://unit.test'+url).searchParams,instrument=params.get('instrument'),timeframe=params.get('timeframe');return {ok:true,json:async()=>({instrument,timeframe,server_us:1e6,candles:bars,flow:{bars:[]},drawings:[],metadata:{symbol:'PAXGUSD',source:'delta',capabilities:{volume:true}},live:{instrument,timeframe,server_us:1e6},delivery:{live_transport:'poll'}})};};
 e.load('chart-grid');c.ChartGrid.changed({instrument:'delta:PAXGUSD'});c.ChartGrid.setLayout(2);await e.flush();assert.equal(e.charts.length,1);assert.equal(e.charts[0].options.crosshair.mode,c.LightweightCharts.CrosshairMode.Normal,'companion horizontal crosshair follows pointer rather than candle-close magnet');assert.equal(records>0,true);
 c.ChartGrid.setLayout(1);assert.equal(toolsClosed,1);assert.equal(e.charts[0].removed,true);console.log('Companion creation sets normal crosshair mode and releases chart tools when removed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
