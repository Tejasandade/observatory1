"""Regression of the client's September BTC leg using saved public API data."""
import json
from pathlib import Path
from types import SimpleNamespace
from gold_observatory.providers import Packet,normalize
from gold_observatory.models import iso_us
from gold_observatory.methodology import selected_leg
from gold_observatory.chart_patterns import current_chart


def test_four_hour_fixed_slot_outranks_three_hour_on_four_hour_chart():
    fixture=json.loads((Path(__file__).parent/'fixtures/btc-reported-fvg-v27.json').read_text(encoding='utf-8'))
    receipt=iso_us('2026-10-07T18:00:00Z')
    series={('delta:BTCUSD',f):normalize(Packet('delta','candles:'+f,dict(result=fixture[f]),receipt,True,'delta:BTCUSD')) for f in ('1h','4h')}
    leg=dict(id='reported-btc-leg',timeframe='4h',created_us=receipt,
        anchors=[dict(time_us=iso_us('2026-09-21T12:00:00Z')),dict(time_us=iso_us('2026-09-24T04:00:00Z'))],mtl_frames=['4h','3h','1h'])
    r=selected_leg(SimpleNamespace(series=series),'delta:BTCUSD',leg)
    bears=[z for z in r['zones'] if z['direction']=='bearish']
    assert bears and {z['timeframe'] for z in bears}=={'4h'}
    assert (bears[0]['lower'],bears[0]['upper'])==(85906.5,85959)
    assert bears[0]['start_us']==iso_us('2026-09-23T04:00:00Z')
    chart=current_chart(series[('delta:BTCUSD','4h')],'delta:BTCUSD','4h')
    found=next(z for z in chart['zones'] if z['direction']=='bearish' and z['start_us']==bears[0]['start_us'])
    assert (found['lower'],found['upper'],found['confirmed_us'])==(bears[0]['lower'],bears[0]['upper'],bears[0]['confirmed_us'])
    leg['mtl_frames']=['3h','1h']
    smaller=selected_leg(SimpleNamespace(series=series),'delta:BTCUSD',leg)
    assert {z['timeframe'] for z in smaller['zones'] if z['direction']=='bearish'}=={'3h'}
