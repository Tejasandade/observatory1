"""Local UI QA fixture. Synthetic prices, no credentials and no provider connections.

Run explicitly: python -m tests... is not used (tests is not a package).
From the project root: python tests/quant_preview.py --database <new scratch DB>
"""
import argparse
import asyncio
import math
import sys
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uvicorn
from fastapi.responses import HTMLResponse

from gold_observatory.app import create_app, STATIC
from gold_observatory.forecast import forecast, walk_forward
from gold_observatory.live_forecast import prepare, estimate
from gold_observatory.models import Candle, Event, now_us


def preview(database,minute_fixture=False):
    app = create_app(database, offline=True)
    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        async with original(app):
            rt = app.state.runtime
            now = now_us()
            duration=300_000_000
            end = now // duration * duration
            value = 4100.
            for i in range(480):
                opening = value
                value += math.sin(i * .7) * 2 + math.cos(i * .19)
                start = end - (480 - i) * duration
                c = Candle(timeframe='5m', start_us=start, end_us=start + duration,
                           open=opening, high=max(opening, value) + .8, low=min(opening, value) - .7,
                           close=value, complete=True, price_basis='venue_trades', volume=100 + i, volume_unit='contracts')
                rt.engine.apply(Event(instrument='delta:PAXGUSD', event_us=c.end_us,
                                      received_us=c.end_us, channel='candles:5m', historical=True, payload=c))
            rt.products['delta:PAXGUSD']={'tick_size':.01}
            rows = rt.forecasts.bars(rt.engine.series[('delta:PAXGUSD', '5m')])
            f = forecast(rows, 'delta:PAXGUSD', '5m', now, .01)
            f['diagnostic'] = await asyncio.to_thread(walk_forward, rows, .01)
            # Replace only this test process's route responses. No live feed is
            # started and the app remains offline. Production routes are untouched.
            app.state.preview_forecast = f
            app.state.preview_context = prepare(rows, f, now)
            rt.store.add_level({'instrument':'delta:PAXGUSD','label':'QA resistance','type':'custom','direction':'neutral','lower':value+3,'upper':value+3,'timeframe':'5m','notes':'Synthetic UI test'},'qa-level',now)
            await asyncio.to_thread(rt.forecasts.research.refresh)
            research=rt.forecasts.research.predict(rows,'delta:PAXGUSD','5m',now,.01)
            app.state.preview_research=research or {'status':'unavailable','message':'No research fixture context','execution_eligible':False}
            if research:rt.forecasts.research.cache[('delta:PAXGUSD','5m')]=research
            rt.forecasts.journal.save(f)
            yield

    app.router.lifespan_context = lifespan

    async def quant_preview(level:float|None=None,invalidation:float|None=None,horizon:int=6):
        context = app.state.preview_context
        start = context['origin_end_us']
        # Freeze the QA clock at half a synthetic bar so a screenshot remains
        # reproducible after wall-clock time advances. Marks still vary.
        now = start + 150_000_000
        mark = context['reference_close'] + .4 * math.sin(now_us() / 9e6)
        live = {'status': 'forming', 'forming': {'start_us': start, 'end_us': start + 300_000_000,
                'open': context['reference_close'], 'close': mark, 'received_us': now,
                'rest_received_us': now}, 'last_trade': {'price': mark, 'event_us': now, 'received_us': now}}
        import copy
        research=copy.deepcopy(app.state.preview_research)
        if level is not None and research.get('id'):
            research['level_estimate']=app.state.runtime.forecasts.research.probe(research,level,invalidation,min(horizon,len(research['points'])))
        evidence={'origins':400,'accuracy':.65,'baseline_accuracy':.64,'brier':.45,'baseline_brier':.48,
            'research_gate_passed':False,'selective':{'calls':120,'coverage':.3,'accuracy':.75}}
        minute={'id':'synthetic-minute','instrument':'delta:PAXGUSD','timeframe':'5m','status':'experimental','study_id':'synthetic','synthetic':True,
            'model_version':'minute-multiscale-v2:synthetic','feature_count':65,'context_minutes':240,
            'parent_start_us':start,'issued_us':now,'server_us':now,'completed_minutes':2,'as_of_us':start+120_000_000,
            'valid_until_us':now+60_000_000,'targets':{
                'forming':{'start_us':start,'end_us':start+300_000_000,'probabilities':{'up':.72,'flat':.03,'down':.25},'evidence':evidence},
                'next':{'start_us':start+300_000_000,'end_us':start+600_000_000,'probabilities':{'up':.48,'flat':.04,'down':.48},'evidence':evidence}}}
        return {'forecast': app.state.preview_forecast, 'nowcast': estimate(context, live, now,level,invalidation,min(6,horizon)), 'research':research,'models': [],
                'minute_model':minute if minute_fixture else None,
                'flow_model':{'status':'collecting','directional_proof':{'supported':False,'status':'collecting','targets':0,
                    'days':0,'selected_calls':0,'window_end_us':now+30*86400000000},'execution_eligible':False} if minute_fixture else None,
                'quality': {'label': 'SYNTHETIC UI TEST · no accuracy claim'},
                'paper': {'status': 'UI QA / SYNTHETIC DATA', 'items': []},
                'execution': {'live_orders_enabled': False}}

    # A QA-specific page is visibly labelled; localhost-only on a separate port.
    async def home():
        return HTMLResponse((STATIC / 'index.html').read_text(encoding='utf-8').replace('Gold Observatory', 'Quant UI QA — synthetic data').replace('GOLD <b>OBSERVATORY</b>', 'QUANT <b>UI TEST</b>'))

    app.add_api_route('/api/quant', quant_preview, methods=['GET'])
    app.add_api_route('/', home, methods=['GET'])
    app.router.routes.insert(0, app.router.routes.pop())
    app.router.routes.insert(0, app.router.routes.pop())
    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', required=True)
    parser.add_argument('--minute-fixture',action='store_true')
    args = parser.parse_args()
    uvicorn.run(preview(args.database,args.minute_fixture), host='127.0.0.1', port=8766, log_level='warning')
