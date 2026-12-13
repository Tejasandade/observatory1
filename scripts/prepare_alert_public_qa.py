"""Focused public alert UI/delivery status check; no market alerts are created."""
from pathlib import Path
root=Path(__file__).resolve().parents[1]
source=(root/'artifacts/qa-public-v20.py').read_text(encoding='utf-8')
prefix=source.split('            result={}')[0]
cleanup=source.split('\n    finally:\n',1)[1].split('\ndef check_uncached_history')[0]
body='''            result={}
            await evaluate("document.getElementById('instrument').value='delta:PAXGUSD';setFrame('1m');true")
            await wait("state?.instrument==='delta:PAXGUSD' && state.timeframe==='1m' && state.candles.length>0")
            await asyncio.sleep(4)
            result['capture']=await evaluate("({fatal:state.fatal,offline:state.offline,revision:state.revision,queue:state.queue_depth,liveStatus:state.live?.analysis?.status,clock:state.clock?.status})")
            assert not result['capture']['fatal'] and not result['capture']['offline']
            assert result['capture']['liveStatus']=='live'
            first_revision=result['capture']['revision']
            await asyncio.sleep(4)
            assert await evaluate('state.revision')>first_revision
            result['server']=await evaluate("fetch('/api/chart-alerts?instrument=all').then(async r=>{let b=await r.json();return {http:r.status,detail:b.detail,telegram:b.telegram,watches:b.watches,alerts:(b.items||[]).map(a=>({status:a.status,creator:a.owner_username||'owner',basis:a.basis})),deliveries:b.deliveries};})")
            print(json.dumps(result['server']))
            assert result['server']['telegram']['connected'] and result['server']['telegram']['last_poll']
            assert all(w['fresh'] for w in result['server']['watches'].values())
            await evaluate("document.getElementById('chart-alerts-button').click();true")
            await call('Runtime.evaluate',{'expression':"document.getElementById('alert-enable-sound').click()",'userGesture':True})
            await asyncio.sleep(1)
            await evaluate("document.getElementById('alert-test-browser').click();true")
            result['ui']=await evaluate("({sound:document.getElementById('alert-enable-sound').textContent,browser:document.getElementById('alert-browser-status').textContent,telegram:document.getElementById('alert-telegram-status').textContent,notice:document.querySelector('.chart-alert-toast')?.textContent,permissionButton:!!document.getElementById('alert-enable-desktop'),sheetVisible:!document.getElementById('chart-alert-sheet').hidden,overflow:document.documentElement.scrollWidth>innerWidth})")
            assert result['ui']['sound']=='Sound enabled' and result['ui']['browser'].startswith('Sound played.')
            assert 'Test alert' in result['ui']['notice'] and result['ui']['permissionButton'] and not result['ui']['overflow']
            await evaluate("document.getElementById('chart-time-zone').value='Asia/Kolkata';document.getElementById('chart-time-zone').dispatchEvent(new Event('change'));document.getElementById('chart-hour-format').value='12';document.getElementById('chart-hour-format').dispatchEvent(new Event('change'));true")
            await asyncio.sleep(2)
            result['clock']=await evaluate("({label:ChartClock.label(),sample:ChartClock.format(Date.parse('2026-10-06T18:45:00Z')*1000),axis:ChartClock.tick(Date.parse('2026-10-06T18:45:00Z')/1000,3),header:document.getElementById('clock').textContent,footer:document.getElementById('chart-clock-label').textContent})")
            assert result['clock']['label']=='IST' and '12:15:00 AM IST' in result['clock']['sample'] and 'Oct 07' in result['clock']['sample']
            assert result['clock']['axis']=='12:15 AM' and result['clock']['footer']=='IST'
            assert 'IST' in result['clock']['header']
            shot=await call('Page.captureScreenshot',{'format':'png'})
            (ART/f'public-alerts-v21-{width}.png').write_bytes(base64.b64decode(shot['data']))
            result['errors']=errors;assert not errors
            (ART/f'public-alerts-v21-{width}.json').write_text(json.dumps(result,indent=2))
            print(json.dumps(result,indent=2))
            await evaluate("document.getElementById('workspace-signout').click();true")
            await call('Browser.close')
'''
(root/'artifacts/qa-public-alerts.py').write_text(prefix+body+'\n    finally:\n'+cleanup+"\nif __name__=='__main__':asyncio.run(main())\n",encoding='utf-8')
