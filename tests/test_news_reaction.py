from copy import deepcopy
from types import SimpleNamespace

import pytest

from gold_observatory.models import Candle,Event
from gold_observatory.features import MarketEngine
from gold_observatory.news_reaction import observation,recent_window,assess,MINUTE,RECOVERY_WINDOW
from gold_observatory.signal_policy import PolicySettings,assess as policy_assess
from test_signal_decisions import service,source,NOW


def event(at=None,markets=None):
    return {'title':'Reviewed scheduled release','at_us':at if at is not None else NOW-7*MINUTE,
            'source':'https://example.test/release','instruments':markets or []}


def calendar():
    settings=PolicySettings(news_guard=True,automatic_calendar=False,
        calendar=[event()],calendar_verified_until_us=NOW+2*86400*MINUTE).model_dump()
    settings['_calendar_reviewed_us']=NOW
    return settings


def engine(*,start=None,received=None,volume=20.,market='delta:BTCUSD'):
    start=NOW-2*MINUTE if start is None else start
    row=Event(instrument=market,event_us=start+MINUTE,
        received_us=received if received is not None else start+MINUTE+1_000_000,
        channel='fixture',payload=Candle(timeframe='1m',start_us=start,end_us=start+MINUTE,
           open=100,high=101,low=99,close=100.5,volume=volume,volume_unit='contracts',complete=True,price_basis='venue_trades'))
    result=MarketEngine();result.apply(row);return result


def test_observation_uses_native_completed_available_candle_and_keeps_basis():
    e=engine();o=observation(e,'delta:BTCUSD',NOW)
    assert o['event_id'] and o['volume']==20 and o['volume_unit']=='contracts'
    assert o['body_direction']=='up' and o['range']==2
    assert observation(e,'delta:PAXGUSD',NOW) is None
    assert observation(engine(received=NOW+1),'delta:BTCUSD',NOW) is None
    assert observation(None,'delta:BTCUSD',NOW) is None


def test_expired_restricted_window_requires_observable_post_window_data():
    settings=calendar();c=source()
    blocked=policy_assess(settings,{},c,NOW)
    assert blocked['status']=='blocked' and blocked['post_news']['status']=='waiting'
    assert any('completed 1m' in r for r in blocked['reasons'])
    settings['_post_news_context']=observation(engine(),'delta:BTCUSD',NOW)
    passed=policy_assess(settings,{},c,NOW)
    assert passed['status']=='normal',passed['reasons']
    assert passed['post_news']['status']=='qualified' and not passed['execution_eligible']
    assert passed['post_news']['reaction_candle']['end_us']<=NOW


@pytest.mark.parametrize('mutation,part',[
    (lambda e,c:e.update(start_us=NOW-3*MINUTE,end_us=NOW-2*MINUTE),'completed 1m'),
    (lambda e,c:e.update(received_us=NOW+1),'completed 1m'),
    (lambda e,c:e.update(instrument='delta:PAXGUSD'),'completed 1m'),
    (lambda e,c:e.update(volume=0),'provider activity'),
    (lambda e,c:e.update(volume=None),'provider activity'),
    (lambda e,c:c['geometry'].update(quote_event_us=NOW-60_000_000),'must follow'),
    (lambda e,c:c['geometry'].update(quote_event_us=NOW-6_000_000),'must follow'),
    (lambda e,c:c['last_quote'].update(bid=99),'spread remains'),
])
def test_bad_post_release_context_never_qualifies(mutation,part):
    settings=calendar();context=observation(engine(),'delta:BTCUSD',NOW);c=source()
    mutation(context,c)
    settings['_post_news_context']=context
    result=policy_assess(settings,{},c,NOW)
    assert result['status']=='blocked' and any(part in r for r in result['reasons'])


def test_news_guard_scope_normal_mode_and_recovery_toggle():
    settings=calendar();c=source()
    settings['news_guard']=False
    assert policy_assess(settings,{},c,NOW)['status']=='normal'
    settings['news_guard']=True;settings['post_news_checks']=False
    assert policy_assess(settings,{},c,NOW)['status']=='normal'
    settings['post_news_checks']=True;settings['calendar'][0]['instruments']=['delta:PAXGUSD']
    assert policy_assess(settings,{},c,NOW)['status']=='normal'
    settings['calendar']=[event(NOW-36*MINUTE)]
    assert policy_assess(settings,{},c,NOW)['status']=='normal'
    # Existing news restrictions still apply when post-window checks are off.
    settings['post_news_checks']=False;settings['calendar']=[event(NOW)]
    assert any('Restricted news window' in r for r in policy_assess(settings,{},c,NOW)['reasons'])


def test_activity_zero_on_latest_bar_does_not_fall_back_to_older_active_bar():
    e=engine(start=NOW-3*MINUTE)
    latest=engine(volume=0).series[('delta:BTCUSD','1m')][-1]
    e.apply(latest)
    o=observation(e,'delta:BTCUSD',NOW)
    assert o['end_us']==NOW-MINUTE and o['volume']==0
    window=recent_window([event()],'delta:BTCUSD',5,NOW)
    assert assess(window,source(),NOW,o)['status']=='waiting'


def test_chart_admission_delivery_and_watch_share_news_checks_per_user():
    svc=service();settings=calendar();settings.pop('_calendar_reviewed_us')
    svc.policy.write('alice',0,settings=settings,now=NOW)
    x=source()
    ui=svc.evaluate('alice',x,NOW)
    admission=svc.admit('alice',x,NOW)
    delivered=svc.delivery('alice',x,NOW)
    watch=svc.watch('alice',{'entry_assessment':x},NOW)
    assert all(not r['paper_entry_eligible'] for r in (ui,admission,delivered,watch))
    assert len({r['decision_key'] for r in (ui,admission,delivered,watch)})==1
    assert svc.policy.workspace.db.execute('SELECT COUNT(*) FROM signal_reservations').fetchone()[0]==0
    assert svc.evaluate('bob',x,NOW)['paper_entry_eligible']
    svc.runtime.engine=engine()
    qualified=svc.evaluate('alice',x,NOW)
    assert qualified['paper_entry_eligible'] and qualified['post_news']['status']=='qualified'
    assert 'news_reaction.py' in qualified['gate_code_identity']
    assert svc.delivery('alice',x,NOW)['decision_key']==qualified['decision_key']
    svc.policy.workspace.close()


def test_future_release_is_not_treated_as_a_completed_reaction():
    assert recent_window([event(NOW+MINUTE)],'delta:BTCUSD',5,NOW) is None
    latest=event();older=event(NOW-8*MINUTE)
    w=recent_window([latest,older],'delta:BTCUSD',5,NOW)
    assert w['event_us']==latest['at_us']
    assert w['recovery_until_us']==latest['at_us']+5*MINUTE+RECOVERY_WINDOW
