"""Provisional intrabar measurements, excluded from confirmed features/signals."""
from statistics import fmean
from .features import analyze
from .models import Candle, Event
from .timeframes import chart_view

VERSION = 'intrabar-observations-v1'


def live_observation(engine, instrument, frame, live, bars=None):
    bar = live.get('forming')
    if not bar:
        return {'version': VERSION, 'status': 'unavailable', 'observation': None}
    # Use the same reference definitions as closed bars, but never apply this
    # temporary event to the market engine or journal a confirmed feature.
    if bars is None:
        bars, _, _ = chart_view(engine, instrument, frame)
    prior = [e for e in bars if e.payload.end_us <= bar['start_us'] and e.received_us <= live['server_us']][-20:]
    # Derived chart intervals (e.g. 3m / 2h / calendar months) are views of
    # validated native inputs, not new provider-admissible candle timeframes.
    # Match chart_view's internal construction without weakening admission.
    candle = Candle.model_construct(**{k: bar[k] for k in Candle.model_fields})
    provisional = Event.model_construct(instrument=instrument, event_us=candle.end_us,
        received_us=candle.end_us, channel='display_only', payload=candle.model_copy(update={'complete': True}))
    feature = analyze(prior + [provisional])
    o = feature['observation']
    # Returns use open, while a separate field retains previous-close change.
    o['previous_close_return_bps'] = o.pop('return_bps')
    o['open_return_bps'] = (bar['close'] / bar['open'] - 1) * 10000
    o['volume_vs_full_bar_mean'] = o.pop('relative_volume20')
    o['volume_baseline_note'] = 'Accumulated snapshot versus prior full bars; not final relative volume or time-normalized activity.'
    for key in ('realized_vol20_bps', 'efficiency20', 'momentum20_bps', 'rolling20_bar_weighted_price_proxy'):
        o.pop(key, None)
    now = live['server_us']
    lagged = None
    # Broker finalization deliberately holds the immediately previous bar for
    # 30s. Show an explicitly older reference in that window, never invent the
    # missing bar or inject provisional observations into confirmed features.
    if (bar.get('interval_basis') == 'broker_session_estimate' and prior and
        0 <= now-bar['start_us'] < 30_000_000 and
        bar['start_us']-prior[-1].payload.end_us == bar['end_us']-bar['start_us']):
        contiguous=[prior[-1]]
        for e in reversed(prior[:-1]):
            if e.payload.end_us != contiguous[0].payload.start_us:break
            contiguous.insert(0,e)
        candles=[e.payload for e in contiguous]
        atr=fmean(max(b.high-b.low,abs(b.high-a.close),abs(b.low-a.close))
                  for a,b in zip(candles[-15:-1],candles[-14:])) if len(candles)>=15 else None
        mean=fmean(c.volume for c in candles[-20:]) if len(candles)>=20 and all(c.volume is not None for c in candles[-20:]) else None
        lagged={'end_us':candles[-1].end_us,'bars':len(candles),'atr14':atr,
                'volume_vs_full_bar_mean':bar['volume']/mean if mean and bar['volume'] is not None else None,
                'note':'Older confirmed-bar reference while the previous broker bar awaits 30s admission.'}
    return {'version': VERSION, 'status': 'provisional', 'observation': o,
        'lagged_reference':lagged,
        'progress': max(0, min(1, (now-bar['start_us'])/(bar['end_us']-bar['start_us']))),
        'remaining_s': max(0, (bar['end_us']-now)/1e6),
        'reference_prior_bars': feature['quality']['contiguous_prior_bars'],
        'developing_patterns': feature['interpretation']['patterns'],
        'basis': 'Developing OHLC; references use completed bars only. May change before close. No entry confirmation.',
        'volume_basis': bar['volume_basis'], 'oi_status': 'No forming-interval OI observation available'}
