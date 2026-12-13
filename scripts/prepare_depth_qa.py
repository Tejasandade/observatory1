"""Prepare a focused public check without opening the client's browser session."""
from pathlib import Path

root = Path(__file__).resolve().parents[1]
source = (root / 'artifacts/qa-public-v20.py').read_text(encoding='utf-8')
prefix = source.split('            result={}')[0]
cleanup = source.split('\n    finally:\n', 1)[1].split('\ndef check_uncached_history')[0]
body = '''            result={}
            await evaluate("document.getElementById('instrument').value='delta:PAXGUSD';setFrame('1h');true")
            await wait("state?.instrument==='delta:PAXGUSD' && state.timeframe==='1h' && state.candles.length>0")
            await evaluate("document.getElementById('show-liquidity-heatmap').checked=true;document.getElementById('show-liquidity-heatmap').dispatchEvent(new Event('change'));ChartLiquidity.observe(state);true")
            await asyncio.sleep(22)
            result['depth']=await evaluate("(()=>{const d=ChartLiquidity.insetData(state);return {samples:d?.samples.length,fresh:d?.fresh,priceLow:d?.low,priceHigh:d?.high,coverage:d?.coverage,note:document.getElementById('liquidity-coverage').textContent,bars:state.candles.length,bookAge:state.book?.age_s,overflow:document.documentElement.scrollWidth>innerWidth,theme:document.documentElement.dataset.theme}})()")
            assert result['depth']['samples']>=2 and result['depth']['fresh'] and not result['depth']['overflow']
            result['render']=await evaluate("(()=>{const fills=[],texts=[],ctx={save(){},restore(){},beginPath(){},rect(){},clip(){},strokeRect(){},setLineDash(){},fillRect(...r){fills.push(r)},fillText(t){texts.push(t)}};ChartLiquidity.paint(ctx,1600,600,qaMainChart,qaMainSeries,state,state.candles);return {liveTitle:texts.includes('Delta resting depth · LIVE'),inset:fills.some(r=>r[2]>=230&&r[3]>=190),cells:fills.filter(r=>r[0]>1280&&r[1]<240&&r[3]>=2&&r[3]<=8).length}})()")
            assert result['render']['liveTitle'] and result['render']['inset'] and result['render']['cells']>0
            shot=await call('Page.captureScreenshot',{'format':'png'})
            (ART/f'public-depth-hour-dark-{width}.png').write_bytes(base64.b64decode(shot['data']))
            await evaluate("document.getElementById('workspace-theme').value='light';document.getElementById('workspace-theme').dispatchEvent(new Event('change'));true")
            await asyncio.sleep(2)
            shot=await call('Page.captureScreenshot',{'format':'png'})
            (ART/f'public-depth-hour-light-{width}.png').write_bytes(base64.b64decode(shot['data']))
            result['authenticated_state']=await evaluate("fetch('/api/state?instrument=delta:PAXGUSD&timeframe=1h').then(r=>r.status)")
            assert result['authenticated_state']==200
            import sqlite3
            sys.path.insert(0,str(ROOT))
            from gold_observatory.access import password_matches
            client_password=next(l.split(': ',1)[1] for l in handoff.splitlines() if l.startswith('Client passphrase: '))
            with sqlite3.connect((PRIVATE/'access.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
                row=db.execute("SELECT role,enabled,password_hash FROM users WHERE username='client'").fetchone()
            result['client_account']={'enabled':bool(row and row[1]),'role':row[0] if row else None,'credential_valid':bool(row and password_matches(client_password,row[2]))}
            assert result['client_account']['enabled'] and result['client_account']['credential_valid']
            result['errors']=errors
            assert not errors
            (ART/f'public-depth-hour-{width}.json').write_text(json.dumps(result,indent=2))
            print(json.dumps(result,indent=2))
            await evaluate("document.getElementById('workspace-signout').click();true")
            await call('Browser.close')
'''
(root / 'artifacts/qa-public-depth.py').write_text(prefix+body+'\n    finally:\n'+cleanup+"\nif __name__=='__main__':asyncio.run(main())\n",encoding='utf-8')
