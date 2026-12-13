import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient
from gold_observatory.app import create_app
from gold_observatory.drawings import DrawingInput
from gold_observatory.features import MarketEngine
from gold_observatory.methodology import selected_leg
from test_core import BASE, event


def drawing(**updates):
    return dict(instrument='delta:PAXGUSD',timeframe='1m',kind='fib',label='Test Fib',
                anchors=[dict(time_us=BASE,price=4000),dict(time_us=BASE+60_000_000,price=4020)],**updates)


def test_custom_colour_validation_and_round_trip(tmp_path):
    with TestClient(create_app(str(tmp_path/'colours.sqlite3'),offline=True)) as client:
        assert client.post('/api/drawings',json=drawing(color='#bD4f95')).status_code==201
        assert client.get('/api/state').json()['drawings'][0]['color']=='#bD4f95'
    for value in ['#123','#12345678','transparent','url(x)','red;stroke:black']:
        with pytest.raises(ValidationError):
            DrawingInput.model_validate(drawing(color=value))


def test_fib_and_mtl_configuration_validated_and_persisted(tmp_path):
    d=drawing(fib_levels=[0,.5,1,1.618],locked=True,mtl_frames=['1h','1m'],mtl_hidden=['a'*64])
    with TestClient(create_app(str(tmp_path/'db.sqlite3'),offline=True)) as c:
        identifier=c.post('/api/drawings',json=d).json()['id']
        saved=c.get('/api/state').json()['drawings'][0]
        assert saved['fib_levels']==d['fib_levels'] and saved['locked'] is True
        moved={**d,'anchors':[dict(time_us=BASE,price=4001),dict(time_us=BASE+120_000_000,price=4021)]}
        assert c.put('/api/drawings/'+identifier,json=moved).status_code==200
        assert c.post('/api/drawings/'+identifier+'/archive',json={}).status_code==200
        assert not c.get('/api/state').json()['drawings']
        assert c.app.state.runtime.store.db.execute('select count(*) from drawings').fetchone()[0]==3
    for update in [dict(fib_levels=[0,float('nan')]),dict(fib_levels=[0,0]),dict(fib_levels=[0,5]),
                   dict(mtl_frames=['1m','1m']),dict(mtl_frames=['1s']),dict(mtl_hidden=['x'*65])]:
        with pytest.raises(ValidationError):DrawingInput.model_validate(drawing(**update))
    bad=drawing();bad['anchors'][1]['price']=bad['anchors'][0]['price']
    with pytest.raises(ValidationError):DrawingInput.model_validate(bad)


def mtl_engine():
    engine=MarketEngine()
    for frame,step in [('1m',1),('5m',5)]:
        for i,(lo,hi,cl) in enumerate([(100,102,101),(101,104,103),(103,106,105)]):
            e=event(i*step,close=cl)
            bar=e.payload.model_copy(update=dict(timeframe=frame,low=lo,high=hi,end_us=BASE+(i+1)*step*60_000_000))
            e=e.model_copy(update=dict(payload=bar,event_us=bar.end_us,received_us=bar.end_us+10_000_000))
            engine.apply(e)
    return engine


def leg(**kw):
    return dict(id='leg',timeframe='1m',anchors=[dict(time_us=BASE),dict(time_us=BASE+2*60_000_000)],
                created_us=BASE+20*60_000_000,mtl_frames=['5m','1m'],**kw)


def test_mtl_highest_enabled_winner_midpoints_and_hidden_zone():
    engine=mtl_engine()
    result=selected_leg(engine,'delta:PAXGUSD',leg())
    assert len(result['zones'])==1
    z=result['zones'][0]
    assert z['timeframe']=='5m' and (z['lower'],z['upper'],z['midpoint'])==(102,103,102.5)
    assert z['c1']==101.5 and z['c2']==101.5
    assert z['available_us']>=BASE+20*60_000_000
    hidden=selected_leg(engine,'delta:PAXGUSD',leg(mtl_hidden=[z['id']]))
    assert not hidden['zones'] and hidden['hidden_count']==1
    d=leg();d['mtl_frames']=['1m']
    assert selected_leg(engine,'delta:PAXGUSD',d)['zones'][0]['timeframe']=='1m'


def test_default_scan_includes_pine_two_hour_slot_and_current_is_last():
    engine=mtl_engine()
    for i,(lo,hi,cl) in enumerate([(100,102,101)]*2+[(101,104,103)]*2+[(103,106,105)]*2):
        e=event(i*60,close=cl)
        c=e.payload.model_copy(update=dict(timeframe='1h',low=lo,high=hi,end_us=BASE+(i+1)*3600_000_000))
        engine.apply(e.model_copy(update=dict(payload=c,event_us=c.end_us,received_us=c.end_us+10_000_000)))
    d=leg();d.pop('mtl_frames')
    result=selected_leg(engine,'delta:PAXGUSD',d)
    assert '2h' in result['enabled_frames']
    assert result['zones'] and all(z['timeframe']=='2h' for z in result['zones'])
    assert result['frame_coverage']['2h']==3


def test_mtl_outside_overlap_is_distinct_group_and_gaps_reset():
    engine=mtl_engine();d=leg(mtl_outside=True);d['anchors'][0]['time_us']=BASE+60_000_000
    result=selected_leg(engine,'delta:PAXGUSD',d)
    assert result['zones'] and all(z['outside'] for z in result['zones'])
    d['mtl_outside']=False
    assert not selected_leg(engine,'delta:PAXGUSD',d)['zones']
    engine.series[('delta:PAXGUSD','5m')].pop(1)
    d['mtl_frames']=['5m'];d['mtl_outside']=True
    assert not selected_leg(engine,'delta:PAXGUSD',d)['zones']


def test_origin_proxy_uses_stored_candle_and_observed_close_invalidation():
    engine=mtl_engine();d=leg();d['mtl_frames']=['1m']
    for i,lo,hi,cl in [(3,102,106,104),(4,98,103,99)]:
        e=event(i,close=cl)
        engine.apply(e.model_copy(update={'payload':e.payload.model_copy(update={'low':lo,'high':hi})}))
    z=selected_leg(engine,'delta:PAXGUSD',d)['zones'][0]
    assert (z['origin_low'],z['origin_high'])==(100,102)
    assert z['origin_status']=='invalidated'
    assert z['origin_first_observed_overlap_us']==BASE+4*60_000_000
    assert z['origin_invalidated_us']==BASE+5*60_000_000
    assert z['origin_status_available_us']>=z['origin_invalidated_us']
    engine=mtl_engine()
    e=event(4,close=104)
    engine.apply(e.model_copy(update={'payload':e.payload.model_copy(update={'low':103,'high':106})}))
    z=selected_leg(engine,'delta:PAXGUSD',d)['zones'][0]
    assert z['origin_status']=='unknown_gap' and z['origin_path_gap'] is True


def test_future_b_uses_observed_extremes_and_missing_history_is_rejected():
    d=leg();d['anchors'][1]['time_us']=BASE+30*60_000_000
    result=selected_leg(mtl_engine(),'delta:PAXGUSD',d)
    assert result['zones'] and result['provisional'] is True
    assert (result['leg_low'],result['leg_high'])==(100,106)
    assert result['observed_through_us']==BASE+3*60_000_000
    d['anchors'][0]['time_us']=BASE-60_000_000
    result=selected_leg(mtl_engine(),'delta:PAXGUSD',d)
    assert not result['zones'] and 'Incomplete' in result['message']
    d=leg();engine=mtl_engine();engine.series[('delta:PAXGUSD','1m')].pop(1)
    assert not selected_leg(engine,'delta:PAXGUSD',d)['zones']


def test_manual_position_independent_prices_side_and_legacy_compatibility(tmp_path):
    data=drawing();data.update(kind='position',position_side='long',target_price=4040)
    data['anchors'][1]['price']=3990
    parsed=DrawingInput.model_validate(data)
    assert parsed.target_price==4040
    legacy={k:v for k,v in data.items() if k not in ('position_side','target_price')}
    assert DrawingInput.model_validate(legacy).target_price is None
    with TestClient(create_app(str(tmp_path/'plans.sqlite3'),offline=True)) as c:
        created=c.post('/api/drawings',json=data).json()
        moved={**data,'anchors':[data['anchors'][0],{**data['anchors'][1],'price':3995}]}
        saved=c.put('/api/drawings/'+created['id'],json=moved).json()
        assert saved['target_price']==4040 and saved['anchors'][0]['price']==4000
        wrong={**moved,'target_price':3999}
        assert c.put('/api/drawings/'+created['id'],json=wrong).status_code==422
        assert c.get('/api/state').json()['drawings'][0]['target_price']==4040
        short={**data,'position_side':'short','target_price':3980,'anchors':[data['anchors'][0],{**data['anchors'][1],'price':4010}]}
        assert c.put('/api/drawings/'+created['id'],json=short).status_code==200
    for values in [dict(position_side='long',target_price=3990),dict(position_side='short'),dict(target_price=float('nan'))]:
        with pytest.raises(ValidationError):DrawingInput.model_validate({**data,**values})


def test_archive_leg_beyond_live_buffer_is_read_only_bounded_and_cached(tmp_path,monkeypatch):
    from gold_observatory.storage import Store
    from gold_observatory.methodology_history import archive_leg
    live=tmp_path/'live.sqlite3';archive=tmp_path/'research.sqlite3'
    store=Store(str(archive));engine=MarketEngine()
    for i in range(800):store.ingest(event(i,historical=True),None,engine)
    # Fixture gap forms early in the archive, before the engine's 600-bar buffer.
    for i,(lo,hi,cl) in enumerate([(100,102,101),(101,104,103),(103,106,105)]):
        e=event(i,close=cl,historical=True)
        e=e.model_copy(update={'payload':e.payload.model_copy(update={'low':lo,'high':hi})})
        store.ingest(e,None,engine)
    store.close();monkeypatch.setenv('GOLD_RESEARCH_DB',str(archive))
    d=leg();d.update(label='Archive leg',mtl_frames=['1m'])
    projected=archive_leg([('research archive',archive)],'delta:PAXGUSD',d)
    assert projected['zones'][0]['lower']==102 and projected['native_rows_read']=={'1m':800}
    assert projected['native_row_limit']==10000
    assert 'not point-in-time' in projected['history_basis']
    data=drawing();data.update(kind='leg',mtl_frames=['1m'],anchors=[dict(time_us=BASE,price=100),dict(time_us=BASE+2*60_000_000,price=106)])
    with TestClient(create_app(str(live),offline=True)) as c:
        saved=c.post('/api/drawings',json=data).json();runtime=c.app.state.runtime
        before=runtime.engine.fingerprint();count=runtime.store.stats()
        result=c.get('/api/methodology',params={'leg_id':saved['id']}).json()
        assert result['zones'] and result['sources']==['research archive']
        again=c.get('/api/methodology',params={'leg_id':saved['id']}).json()
        assert again['analysed_us']==result['analysed_us']
        assert runtime.engine.fingerprint()==before and runtime.store.stats()==count
        assert c.get('/api/methodology',params={'instrument':'fake'}).status_code==400
        c.post('/api/drawings/'+saved['id']+'/archive',json={})
        assert c.get('/api/methodology',params={'leg_id':saved['id']}).status_code==404
