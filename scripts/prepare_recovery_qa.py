"""Reuse private owner QA login; never change the client's session."""
from pathlib import Path
root=Path(__file__).resolve().parents[1]
source=(root/'artifacts/qa-public-v20.py').read_text(encoding='utf-8')
prefix=source.split('            result={}')[0]
cleanup=source.split('\n    finally:\n',1)[1].split('\ndef check_uncached_history')[0]
body='''            result={}
            await evaluate("document.getElementById('instrument').value='delta:PAXGUSD';setFrame('1h');true")
            await wait("state?.instrument==='delta:PAXGUSD' && state.timeframe==='1h' && state.candles.length>0")
            await asyncio.sleep(8)
            result['capture']=await evaluate("({fatal:state.fatal,offline:state.offline,revision:state.revision,live:state.live.analysis.status,previews:state.live.analysis.horizons.flatMap(h=>h.frames).filter(f=>f.live_preview).map(f=>f.timeframe),quoteAge:state.live.quote?(state.server_us-state.live.quote.event_us)/1e6:null,queue:state.queue_depth,overflow:document.documentElement.scrollWidth>innerWidth})")
            assert result['capture']['fatal'] is None and not result['capture']['offline'] and not result['capture']['overflow']
            assert result['capture']['previews'] and result['capture']['live']=='live'
            first_live_stamp=await evaluate('state.live.server_us')
            await asyncio.sleep(6)
            assert await evaluate('state.live.server_us')>first_live_stamp
            result['history']=await evaluate("fetch('/api/chart-history?instrument=delta:PAXGUSD&timeframe=1m&around='+Date.parse('2026-02-24T12:00:00Z')*1000+'&limit=30').then(r=>r.json()).then(p=>({bars:p.candles.length,sources:p.sources,provider:p.provider_history,first:p.candles[0]?.start_us,last:p.candles.at(-1)?.start_us}))")
            assert result['history']['bars']==30 and 'downloaded candle cache' in result['history']['sources'] and result['history']['provider'] is None
            result['footprint']=await evaluate("fetch('/api/order-flow?instrument=delta:PAXGUSD&timeframe=1h').then(r=>r.json()).then(f=>({bars:f.bars.length,budget:f.receipt_budget,basis:f.aggregation_basis,maxError:Math.max(0,...f.bars.map(b=>Math.abs(b.volume-b.cells.reduce((s,c)=>s+c.buy+c.sell+c.unknown,0)))),partial:f.bars.filter(b=>b.coverage_status==='partial').length}))")
            assert result['footprint']['bars']>0 and result['footprint']['budget'] is None and result['footprint']['maxError']<.001
            await evaluate("document.getElementById('candle-style').value='footprint';document.getElementById('candle-style').dispatchEvent(new Event('change'));true")
            await asyncio.sleep(4)
            result['painting']=await evaluate("(()=>{const texts=[],ctx={save(){},restore(){},beginPath(){},rect(){},clip(){},fillRect(){},fillText(t){texts.push(t)}};ChartFlow.footprint(ctx,innerWidth,800,qaMainChart,qaMainSeries,state.flow,state.candles);return {labels:texts.filter(t=>/No trade capture|Partial capture|Unverified coverage/.test(t)).slice(0,12)}})()")
            assert result['painting']['labels']
            shot=await call('Page.captureScreenshot',{'format':'png'});(ART/f'public-recovery-footprint-{width}.png').write_bytes(base64.b64decode(shot['data']))
            result['client_account']='not tested by signing in; session retained'
            result['errors']=errors;assert not errors
            (ART/f'public-recovery-{width}.json').write_text(json.dumps(result,indent=2))
            print(json.dumps(result,indent=2))
            await evaluate("document.getElementById('workspace-signout').click();true")
            await call('Browser.close')
'''
(root/'artifacts/qa-public-recovery.py').write_text(prefix+body+'\n    finally:\n'+cleanup+"\nif __name__=='__main__':asyncio.run(main())\n",encoding='utf-8')
