from gold_observatory.chart_patterns import current_chart, BAR_LIMIT, ZONE_LIMIT
from gold_observatory.methodology import selected_leg
from gold_observatory.runtime import Runtime
from gold_observatory.features import MarketEngine
from gold_observatory.timeframes import chart_view
from test_core import BASE, event


def bar(i, lo, hi, close, **updates):
    e = event(i, close=close, **updates)
    return e.model_copy(update={'payload': e.payload.model_copy(update={'low': lo, 'high': hi})})


def seed():
    return [bar(0,100,102,101), bar(1,101,104,103), bar(2,103,106,105)]


def scan(rows):
    return current_chart(rows, 'delta:PAXGUSD', '1m')


def test_current_frame_custom_state_not_adjacent_three_candles_no_leg_required():
    rows = seed(); rows.insert(2,bar(2,102,103,102.5)); rows[-1]=bar(3,103,106,105)
    result = scan(rows); z=result['zones'][0]
    assert (z['lower'],z['upper'],z['origin_low'],z['origin_high'])==(102,103,100,102)
    assert z['confirmed_us']==BASE+4*60_000_000 and z['available_us']>=z['confirmed_us']
    assert 'c1' not in z and 'c2' not in z # No fabricated A–B extrema.
    engine=MarketEngine()
    for e in rows: engine.apply(e)
    leg=dict(id='comparison',timeframe='1m',anchors=[dict(time_us=BASE),dict(time_us=BASE+3*60_000_000)],
             created_us=BASE+5*60_000_000,mtl_frames=['1m'])
    reference=selected_leg(engine,'delta:PAXGUSD',leg)['zones'][0]
    for field in ('lower','upper','origin_low','origin_high','start_us','confirmed_us'):
        assert z[field]==reference[field]


def test_lifecycle_asof_partial_fill_and_origin_are_separate():
    rows=seed(); first=scan(rows)['zones'][0]
    assert first['gap_status']==first['origin_status']=='untouched'
    partial=scan(rows+[bar(3,102.5,106,105)])['zones'][0]
    assert partial['id']==first['id'] and partial['gap_status']=='partial'
    assert partial['origin_status']=='untouched'
    filled=scan(rows+[bar(3,102,106,104)])['zones'][0]
    assert filled['gap_status']=='filled' and filled['origin_status']=='overlapped'
    assert filled['gap_filled_us']==BASE+4*60_000_000
    final=scan(rows+[bar(3,98,99.5,99),bar(4,100,104,103)])['zones'][0]
    assert final['origin_status']=='invalidated' and final['gap_status']=='filled'
    assert final['origin_invalidated_us']==BASE+4*60_000_000
    assert final['status_available_us']==BASE+5*60_000_000+10_000_000
    assert first['gap_status']=='untouched' and first['origin_status']=='untouched' # Prefix unchanged.


def test_bearish_mirror_and_gap_uncertainty_no_cross_gap_detection():
    rows=[bar(i,210-e.payload.high,210-e.payload.low,210-e.payload.close) for i,e in enumerate(seed())]
    z=scan(rows)['zones'][0]
    assert z['direction']=='bearish' and (z['lower'],z['upper'])==(107,108)
    final=scan(rows+[bar(3,110.5,112,111)])['zones'][0]
    assert final['gap_status']=='filled' and final['origin_status']=='invalidated'
    assert scan([seed()[0],seed()[2]])['zones']==[]
    uncertain=scan(seed()+[bar(4,104,107,106)])['zones'][0]
    assert uncertain['gap_status']==uncertain['origin_status']=='unknown_gap' and uncertain['path_gap']
    touched=scan(seed()+[bar(4,102.5,107,106)])['zones'][0]
    assert touched['gap_first_observed_touch_us'] and touched['gap_status']=='unknown_gap'


def test_market_frame_completion_isolation_and_revision_fingerprint():
    rows=seed();result=scan(rows)
    assert not current_chart(rows,'tiingo:XAUUSD','1m')['zones']
    assert not current_chart(rows,'delta:PAXGUSD','5m')['zones']
    incomplete=rows[-1].model_copy(update={'payload':rows[-1].payload.model_copy(update={'complete':False})})
    assert not scan(rows[:-1]+[incomplete])['zones']
    receipt=rows[-1].model_copy(update={'received_us':rows[-1].received_us+99_000_000})
    corrected=scan(rows[:-1]+[receipt])
    assert corrected['input_digest']!=result['input_digest']
    assert corrected['zones'][0]['id']==result['zones'][0]['id']
    assert corrected['zones'][0]['available_us']==receipt.received_us
    assert scan(rows[:-1]+[bar(2,101.5,106,105)])['zones']==[]


def test_bounded_retention_and_complete_derived_views():
    rows=[bar(i,100+2*i,102+2*i,101.5+2*i) for i in range(1000)]
    result=scan(rows)
    assert result['bar_count']==BAR_LIMIT and result['start_us']==rows[-BAR_LIMIT].payload.start_us
    assert len(result['zones'])<=ZONE_LIMIT and result['truncated_count']>0
    engine=MarketEngine()
    for i,(lo,hi,cl) in enumerate([(100,102,101)]*2+[(101,104,103)]*2+[(103,106,105)]*2):
        engine.apply(bar(i,lo,hi,cl))
    view=chart_view(engine,'delta:PAXGUSD','2m')[0]
    derived=current_chart(view,'delta:PAXGUSD','2m')
    assert derived['bar_count']==3 and derived['zones'][0]['timeframe']=='2m'
    assert current_chart(chart_view(engine,'delta:PAXGUSD','3m')[0],'delta:PAXGUSD','3m')['zones']==[]


def test_snapshot_cached_independent_and_read_only(tmp_path, monkeypatch):
    import gold_observatory.runtime as runtime_module
    rt=Runtime(tmp_path/'chart.sqlite3',offline=True)
    for e in seed(): rt.store.ingest(e,None,rt.engine)
    calls=[]; original=runtime_module.current_chart
    def counted(*args):
        calls.append(1)
        return original(*args)
    monkeypatch.setattr(runtime_module,'current_chart',counted)
    before=rt.engine.fingerprint(),rt.store.stats(),rt.paper.snapshot('delta:PAXGUSD')
    a=rt.snapshot('delta:PAXGUSD','1m');b=rt.snapshot('delta:PAXGUSD','1m')
    assert len(calls)==1 and a['chart_patterns'] is b['chart_patterns']
    assert a['methodology'] is None and a['drawings']==[] and a['chart_patterns']['zones']
    assert (rt.engine.fingerprint(),rt.store.stats(),rt.paper.snapshot('delta:PAXGUSD'))==before
    rt.store.ingest(bar(3,102,106,104),None,rt.engine)
    revised=rt.snapshot('delta:PAXGUSD','1m')
    assert len(calls)==2 and revised['chart_patterns']['zones'][0]['gap_status']=='filled'
    assert not rt.snapshot('tiingo:XAUUSD','1m')['chart_patterns']['zones']
    rt.store.close()
