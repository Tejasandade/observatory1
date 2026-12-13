from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.setup_history import page,page_path,scan_status
from gold_observatory.storage import Store

BTC='delta:BTCUSD';PAXG='delta:PAXGUSD';NOW=1_800_000_000_000_000


def row(identifier,market=BTC,stage='invalidated',paper=None):
    result=dict(id=identifier,instrument=market,stage=stage,updated_us=NOW,timeframe='1h',
                side='long',family='break_retest',reason='Fixture',plan=dict(stop=99,target=103))
    if paper is not None:result['paper']=paper
    return result


def test_paper_view_includes_btc_interrupted_admission_and_excludes_unfilled_setups():
    store=Store(':memory:')
    store.save_autonomous(row('btc-trade',stage='paper_active',paper={'entry':100}))
    store.save_autonomous(row('btc-trade',stage='suspended',paper={'entry':100}))
    for i in range(50):store.save_autonomous(row('cancelled-'+str(i)))
    store.save_autonomous(row('paxg-trade',PAXG,'target_reached',{'entry':100,'net_r':2}))
    result=page(store.db,BTC,scope='paper')
    assert [x['id'] for x in result['items']]==['btc-trade']
    assert result['items'][0]['stage']=='suspended' and 'net_r' not in result['items'][0]['paper']
    assert result['summary']==dict(paper_trades=1,resolved=0,unknown=1,open=0)
    assert len(page(store.db,BTC)['items'])==40
    store.close()


def test_paper_pagination_deduplicates_before_filters_and_keeps_open_paths():
    store=Store(':memory:')
    for i in range(6):store.save_autonomous(row(str(i),stage='paper_active',paper={'entry':100}))
    store.save_autonomous(row('0',stage='target_reached',paper={'entry':100,'net_r':2}))
    first=page(store.db,BTC,scope='paper',limit=3)
    second=page(store.db,BTC,first['next_cursor'],'paper',3)
    ids=[x['id'] for x in first['items']+second['items']]
    assert len(ids)==len(set(ids))==6 and second['next_cursor'] is None
    assert first['summary']==dict(paper_trades=6,resolved=1,unknown=0,open=5)
    assert not page(store.db,BTC,before=2,scope='paper')['items']  # Old active revision of 0 must not reappear.
    store.close()


def test_missing_result_is_unknown_and_empty_paper_object_is_not_an_admission():
    store=Store(':memory:')
    store.save_autonomous(row('missing-result',stage='target_reached',paper={'entry':100}))
    store.save_autonomous(row('no-entry',stage='cancelled',paper={}))
    result=page(store.db,BTC,scope='paper')
    assert len(result['items'])==1 and result['items'][0]['history_outcome']=='unknown'
    assert result['summary']==dict(paper_trades=1,resolved=0,unknown=1,open=0)
    store.close()


def test_history_endpoint_preserves_default_and_validates_scope(tmp_path):
    app=create_app(str(tmp_path/'isolated.sqlite3'),offline=True)
    with TestClient(app) as client:
        db=app.state.runtime.store
        db.save_autonomous(row('btc-trade',stage='suspended',paper={'entry':100}))
        db.save_autonomous(row('unfilled'))
        db.save_autonomous(row('paxg-trade',PAXG,'stopped',{'entry':100,'net_r':-1}))
        route='/api/autonomous/history'
        result=client.get(route,params=dict(instrument=BTC,scope='paper')).json()
        assert [x['id'] for x in result['items']]==['btc-trade']
        assert result['summary']['unknown']==1 and result['summary']['resolved']==0
        assert len(client.get(route,params=dict(instrument=BTC)).json()['items'])==2
        assert client.get(route,params=dict(instrument=BTC,scope='bogus')).status_code==400
        assert client.get(route,params=dict(instrument=BTC,before=-1)).status_code==400
        assert 'Paper trades · including interrupted' in client.get('/').text


def test_history_reader_has_its_own_connection_and_cannot_write(tmp_path,monkeypatch):
    import gold_observatory.setup_history as module
    path=tmp_path/'history.sqlite3';store=Store(str(path));store.save_autonomous(row('unknown',stage='suspended',paper={'entry':100}))
    original=module.page
    def inspect(db,*args,**kwargs):
        import sqlite3
        assert db is not store.db
        with pytest.raises(sqlite3.OperationalError):db.execute('CREATE TABLE forbidden(x)')
        return original(db,*args,**kwargs)
    monkeypatch.setattr(module,'page',inspect)
    assert page_path(path,BTC,scope='paper')['summary']['unknown']==1
    store.close()


def test_memory_only_scan_pulse_distinguishes_scanning_paused_and_no_eligible_entry(monkeypatch):
    from gold_observatory import market_analyst
    from gold_observatory.models import FRAMES
    monkeypatch.setattr(market_analyst,'quote_for',lambda engine,market,now:dict(fresh=True,age_s=.1,receipt_age_s=.1))
    features={(market,frame):[dict(available_us=NOW-1,event_us=NOW-1,quality={'ready':True})]
              for market in (BTC,PAXG) for frame in ('1m','5m','15m','1h','4h','1d')}
    rt=SimpleNamespace(offline=False,fatal=None,broker_blocks=lambda:{},engine=SimpleNamespace(features=features),
        telegram=SimpleNamespace(last_poll=NOW/1e6-.5,last_error=None,settings=SimpleNamespace(status=lambda owner:dict(configured=True,enabled=True,paired=True))))
    pulse=scan_status(rt,NOW)
    assert all(m['state']=='monitoring' and m['ready_frames']==6 and m['eligible_entries']==0 for m in pulse['markets'])
    assert pulse['telegram']['state']=='polling'
    rt.fatal='Capture unavailable'
    assert all(m['state']=='paused' for m in scan_status(rt,NOW)['markets'])
    rt.fatal=None;rt.engine.features[BTC,'1m'][0]['event_us']=NOW-300_000_000
    assert next(m for m in scan_status(rt,NOW)['markets'] if m['instrument']==BTC)['ready_frames']==5
    rt.telegram.settings.status=lambda owner:dict(configured=True,enabled=True,paired=False)
    assert scan_status(rt,NOW)['telegram']['state']=='pairing_required'
