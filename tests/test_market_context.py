import copy,json
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from gold_observatory.app import create_app
from gold_observatory.market_sessions import snapshot,DEFINITIONS
from gold_observatory.market_news import parse,refresh,view
from gold_observatory.signal_intelligence import entry_context
from gold_observatory.models import iso_us

NOW=iso_us('2026-11-02T13:30:00Z')
RSS='''<rss><channel><item><title>Federal Reserve issues FOMC statement</title><link>https://www.federalreserve.gov/newsevents/pressreleases/monetary.htm</link><pubDate>Mon, 02 Nov 2026 13:00:00 GMT</pubDate><description>Unused content</description></item></channel></rss>'''


def test_session_dst_boundaries_mismatched_weeks_and_crypto_weekends():
    def rows(stamp):return {r['id']:r for r in snapshot(iso_us(stamp))['sessions']}
    summer=rows('2026-07-06T12:00:00Z');winter=rows('2026-11-02T12:00:00Z')
    assert summer['new_york']['active'] and not winter['new_york']['active']
    assert summer['london']['active'] and winter['london']['active']
    march=rows('2026-03-16T12:00:00Z') # US DST has changed; UK has not.
    assert march['new_york']['local_clock']=='08:00' and march['london']['local_clock']=='12:00'
    assert not rows('2026-11-02T22:00:00Z')['new_york']['active']
    weekend=snapshot(iso_us('2026-11-01T12:00:00Z'))
    assert not weekend['active'] and 'Crypto' in weekend['basis']
    assert rows('2026-11-01T22:00:00Z')['sydney']['active'] # Local Monday morning.


def test_official_rss_metadata_only_no_inferred_impact_and_bad_links():
    rows=parse(RSS,NOW);assert len(rows)==1
    assert rows[0]['category']=='Monetary policy' and rows[0]['impact']=='unrated' and rows[0]['direction'] is None
    assert 'description' not in rows[0] and rows[0]['observed_us']==NOW
    assert not parse(RSS.replace('www.federalreserve.gov','untrusted.invalid'),NOW)
    assert not parse(RSS.replace('13:00:00 GMT','14:00:00 GMT'),NOW)
    import pytest
    with pytest.raises(ValueError):parse('<!DOCTYPE rss [<!ENTITY a "x">]>'+RSS,NOW)
    with pytest.raises(ValueError):parse(RSS.replace(' GMT',''),NOW)


def test_news_outage_stale_and_future_observation_never_claim_current(tmp_path):
    path=tmp_path/'news.json';first=refresh(path,lambda:RSS,NOW)
    assert view(path,NOW)['status']=='current' and len(first['items'])==1
    assert view(path,NOW+1801e6)['status']=='stale'
    assert not view(path,NOW-1)['items']
    def failed():raise OSError('offline')
    last=refresh(path,failed,NOW+1)
    assert last['status']=='unavailable' and last['items']==first['items']


def test_admission_records_context_conflict_and_known_event_without_directional_news_trade():
    feature={'available_us':NOW-1,'event_us':NOW-1,'quality':{'ready':True},
             'observation':{'range_to_prior_atr':1,'body_ratio':.7},'interpretation':{'state':'directional_down'}}
    engine=SimpleNamespace(features={('delta:PAXGUSD','15m'):[feature]},series={})
    calendar={'updated_us':NOW,'healthy':False,'events':[{'title':'Known scheduled announcement','at_us':NOW+60e6,'instruments':[]}],'sources':{}}
    headline=parse(RSS,NOW)
    with patch('gold_observatory.economic_calendar.view',return_value=calendar),patch('gold_observatory.market_news.view',return_value={'items':headline,'status':'current'}):
        result=entry_context(engine,'delta:PAXGUSD','5m','long',NOW)
    notes=result['trade_context']['notes'];assert any('opposes' in n['text'] for n in notes)
    assert any('incomplete' in n['text'] for n in notes) and result['trade_context']['upcoming_known_events']
    assert result['news_headlines'][0]['direction'] is None and result['session_context']['asof_us']==NOW
    assert not any(k in result for k in ('probability','execution_eligible','buy','sell'))


def test_market_context_api_is_read_only_and_exposes_widget_scope():
    with TestClient(create_app(':memory:',offline=True)) as client:
        before=client.app.state.runtime.store.stats()['events'];r=client.get('/api/market-context')
        assert r.status_code==200 and len(r.json()['sessions']['sessions'])==4
        assert not r.json()['calendar_widget']['engine_data']
        assert client.app.state.runtime.store.stats()['events']==before


def test_calendar_frame_allowlist_is_chart_only_and_does_not_allow_external_scripts():
    from gold_observatory.access import security_headers,AccessSettings
    normal=security_headers(AccessSettings());chart=security_headers(AccessSettings(),calendar=True)
    assert 'tradingview' not in normal['Content-Security-Policy']
    assert 'frame-src https://www.tradingview-widget.com/embed-widget/events/' in chart['Content-Security-Policy']
    assert "script-src 'self';" in chart['Content-Security-Policy'] and "connect-src 'self';" in chart['Content-Security-Policy']
    assert chart['X-Frame-Options']=='DENY' and "frame-ancestors 'none'" in chart['Content-Security-Policy']
