from pathlib import Path
s=Path('artifacts/qa-public-v19.py').read_text().replace('v19','v20')
anchor="            await evaluate(\"document.getElementById('instrument').value='delta:PAXGUSD';setFrame('5m');true\")"
s=s.replace(anchor,"""            await evaluate("document.getElementById('instrument').value='delta:PAXGUSD';setFrame('1m');true")
            await wait("state?.instrument==='delta:PAXGUSD' && state.timeframe==='1m'")
            await evaluate("document.getElementById('workspace-theme').value='light';document.getElementById('workspace-theme').dispatchEvent(new Event('change'));document.getElementById('show-liquidity-heatmap').checked=true;document.getElementById('show-liquidity-heatmap').dispatchEvent(new Event('change'));ChartLiquidity.observe(state);true")
            await asyncio.sleep(5)
            result['appearance_depth']=await evaluate("({theme:document.documentElement.dataset.theme,background:qaMainChart.options().layout.background.color,body:getComputedStyle(document.body).backgroundColor,samples:ChartLiquidity.samples(state.instrument).length,note:document.getElementById('liquidity-coverage').textContent,bookAge:state.book?.age_s})")
            assert result['appearance_depth']['theme']=='light' and result['appearance_depth']['background']=='#ffffff'
            shot=await call('Page.captureScreenshot',{'format':'png'});(ART/f'public-light-depth-v20-{width}.png').write_bytes(base64.b64decode(shot['data']))
            await evaluate("document.getElementById('show-liquidity-heatmap').checked=false;document.getElementById('show-liquidity-heatmap').dispatchEvent(new Event('change'));true")
"""+anchor)
Path('artifacts/qa-public-v20.py').write_text(s)
