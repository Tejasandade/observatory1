const assert=require('node:assert/strict'),{environment}=require('./chart_ui_adapter.cjs');
(async()=>{
 const e=environment(),c=e.context,d=e.document,now=Date.now()*1000;let fetches=0;
 d.body.innerHTML='<div id="chart-layout"></div>';c.AbortSignal=AbortSignal;c.URL=URL;c.ChartClock={format:t=>'IST '+t,label:()=> 'IST',values:()=>({hour12:true}),range:(a,b)=>a+'–'+b};c.ChartSessions={active:()=>[]};
 c.fetch=async()=>{fetches++;return {ok:true,json:async()=>({asof_us:now,calendar:{healthy:true,events:[{at_us:now+300e6,title:'ISM',schedule_current:true}],coverage:'Partial official coverage'},headlines:{items:[]},awareness:{upcoming:[{event_id:'ism',kind:'scheduled',at_us:now+300e6,title:'ISM'}],notices:[]}})}};
 e.load('news-awareness');e.load('market-news-ui');await e.flush();assert.equal(fetches,1,'News sources load even while the drawer is closed');assert.equal(d.getElementById('market-news-launch').dataset.newsState,'soon');
 e.emit(d.getElementById('market-news-launch'),'click');assert.match(d.getElementById('market-calendar-clock').textContent,/IST · 12-hour/);assert.equal(d.getElementById('market-calendar-widget').children.length,0,'External widget is not loaded by default');
 const provider=d.getElementById('market-calendar-provider');provider.open=true;e.emit(provider,'toggle');assert.equal(d.getElementById('market-calendar-widget').children.length,1);provider.open=false;e.emit(provider,'toggle');assert.equal(d.getElementById('market-calendar-widget').children.length,0,'Closing releases the external iframe');
 console.log('News awareness polls without opening the drawer, follows chart clock, and loads the provider widget only on demand.');
})().catch(e=>{console.error(e);process.exitCode=1;});
