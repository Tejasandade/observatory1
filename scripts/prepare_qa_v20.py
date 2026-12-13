from pathlib import Path

s=Path('artifacts/qa-workbench-v19.py').read_text().replace('v19','v20')
anchor="                await js(\"document.getElementById('toggle-activity').click();document.getElementById('chart-display-menu').open=false;true\")"
s=s.replace(anchor,"""                await js("document.getElementById('workspace-theme').value='light';document.getElementById('workspace-theme').dispatchEvent(new Event('change'));document.querySelector('[data-appearance=up]').value='#1260a0';document.querySelector('[data-appearance=up]').dispatchEvent(new Event('input'));document.getElementById('drawing-color').value='#bd4f95';true")
                result['appearance']=await js("({theme:document.documentElement.dataset.theme,background:qaChart.options().layout.background.color,up:qaSeries[0].options().upColor,body:getComputedStyle(document.body).backgroundColor,stored:JSON.parse(localStorage.getItem('observatory-appearance-v1')).custom.light.up})")
                assert result['appearance']['theme']=='light' and result['appearance']['background']=='#ffffff' and result['appearance']['up']=='#1260a0'
                assert result['appearance']['stored']=='#1260a0' and result['appearance']['body']=='rgb(243, 246, 249)'
"""+anchor,1)
anchor="                shot=await call('Page.captureScreenshot',{'format':'png'});(ART/f'footprint-zoom-out-v20-{width}.png').write_bytes(base64.b64decode(shot['data']))"
s=s.replace(anchor,"""                result['historical_volume']=await js("({hist:qaSeries.filter(s=>s.seriesType()==='Histogram').at(-1).data().filter(r=>r.value!=null).length,prices:qaSeries[0].data().length,old:ChartFlow.rows(state.candles,state.flow,'flow')[0],legend:document.getElementById('activity-legend').textContent})")
                assert result['historical_volume']['hist']>=200 and result['historical_volume']['old']['reported_total']>0
                assert 'up' not in result['historical_volume']['old'] and 'total' not in result['historical_volume']['old']
                await js("document.getElementById('candle-style').value='standard';document.getElementById('candle-style').dispatchEvent(new Event('change'));document.getElementById('show-liquidity-heatmap').checked=true;document.getElementById('show-liquidity-heatmap').dispatchEvent(new Event('change'));for(let i=0;i<25;i++){const t=state.candles.at(-1).end_us-60e6+i*2e6;ChartLiquidity.observe({...state,server_us:t,book:{event_us:t,received_us:t,bids:[{price:4008,size:100+i*10},{price:4007.5,size:20}],asks:[{price:4012,size:90}],coverage:'top_15_snapshot'}});}true")
                result['heatmap']=await js("({n:ChartLiquidity.samples(state.instrument).length,note:document.getElementById('liquidity-coverage').textContent})")
                assert result['heatmap']['n']==25 and 'session' in result['heatmap']['note']
                shot=await call('Page.captureScreenshot',{'format':'png'});(ART/f'light-volume-heatmap-v20-{width}.png').write_bytes(base64.b64decode(shot['data']))
                await js("document.getElementById('show-liquidity-heatmap').checked=false;document.getElementById('show-liquidity-heatmap').dispatchEvent(new Event('change'));true")
"""+anchor)
s=s.replace("                result['grid2']=await js(","                await js(\"document.getElementById('workspace-theme').value='dark';document.getElementById('workspace-theme').dispatchEvent(new Event('change'));true\")\n                result['grid2']=await js(",1)
Path('artifacts/qa-workbench-v20.py').write_text(s)
