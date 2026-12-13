from urllib.error import HTTPError

import pytest

from gold_observatory.market_news import parse,refresh,view,SOURCES
from test_market_context import RSS,NOW
from test_signal_decisions import service,source


def bea():
    return RSS.replace('Federal Reserve issues FOMC statement','Personal Income and Outlays')\
        .replace('https://www.federalreserve.gov/newsevents/pressreleases/monetary.htm','https://www.bea.gov/news/2026/personal-income')\
        .replace('13:00:00 GMT','08:00:00 EST')


def test_official_economic_feed_checks_host_timezone_and_keeps_unrated_impact():
    rows=parse(bea(),NOW,'bea')
    assert len(rows)==1 and rows[0]['published_us']==NOW-30*60e6
    assert rows[0]['category']=='Economic release' and rows[0]['provider_id']=='bea'
    assert rows[0]['impact']=='unrated' and rows[0]['direction'] is None
    assert not parse(bea().replace('www.bea.gov','www.bea.gov.attacker.test'),NOW,'bea')
    assert not parse(bea().replace('https://www.bea.gov','https://user@www.bea.gov'),NOW,'bea')
    with pytest.raises(ValueError):parse('<html><body>blocked</body></html>',NOW,'bea')


def test_one_blocked_provider_does_not_hide_other_feeds_or_reset_first_observation(tmp_path):
    path=tmp_path/'news.json'
    def fetch(key):
        if key=='bls':raise HTTPError(SOURCES[key]['url'],403,'Forbidden',{},None)
        return bea() if key=='bea' else RSS
    first=refresh(path,fetch,NOW,providers=tuple(SOURCES))
    assert first['status']=='partial' and len(first['items'])==2
    assert first['sources']['bls']['status']=='unavailable' and first['sources']['bls']['http_status']==403
    assert all(first['sources'][k]['status']=='current' for k in ('fed','bea'))
    later=refresh(path,fetch,NOW+60e6,providers=tuple(SOURCES))
    assert {r['id']:r['observed_us'] for r in later['items']}=={r['id']:NOW for r in first['items']}
    assert view(path,NOW+60e6)['status']=='partial'
    assert view(path,NOW+1900e6)['status']=='stale'


def test_known_release_guard_uses_first_knowledge_not_an_old_publication_window():
    from gold_observatory.signal_policy import PolicySettings
    svc=service();stamp=NOW;candidate=source()
    candidate['confirmed_us']=stamp-2_000_000;candidate['entry_deadline_us']=stamp+60_000_000
    candidate['geometry'].update(quote_event_us=stamp-1_000_000,quote_received_us=stamp-500_000)
    svc.runtime.autonomous.items[candidate['id']]=candidate
    settings=PolicySettings(news_guard=True,automatic_calendar=False,
        calendar_verified_until_us=stamp+2*86400e6).model_dump()
    svc.policy.write('alice',0,settings=settings,now=stamp)
    svc.policy.release_provider=lambda now:{'status':'partial','items':[dict(title='GDP release',url='https://www.bea.gov/news/gdp',
        published_us=stamp-10*60e6,observed_us=stamp,category='Economic release')]}
    svc.policy.write('bob',0,settings=PolicySettings(official_release_guard=False).model_dump(),now=stamp)
    result=svc.evaluate('alice',candidate,stamp)
    assert not result['paper_entry_eligible'] and any('Published release: GDP' in r for r in result['reasons'])
    assert result['release_news']['known_releases']==1
    assert svc.evaluate('bob',candidate,stamp)['paper_entry_eligible']
    # Neither incomplete sources nor an empty list certify reviewed coverage.
    settings['calendar_verified_until_us']=0
    svc.policy.write('alice',1,settings=settings,now=stamp)
    assert any('does not cover' in r for r in svc.evaluate('alice',candidate,stamp)['reasons'])
    svc.policy.workspace.close()


def test_future_observed_or_old_headlines_cannot_enter_policy():
    from gold_observatory.signal_policy import PolicySettings
    svc=service();stamp=NOW
    settings=PolicySettings(news_guard=True,automatic_calendar=False,
        calendar_verified_until_us=stamp+2*86400e6).model_dump()
    svc.policy.write('alice',0,settings=settings,now=stamp)
    svc.policy.release_provider=lambda now:{'status':'current','items':[
        dict(title='Future receipt',url='https://www.bea.gov/news/future',published_us=stamp-1,observed_us=stamp+1,category='Economic release'),
        dict(title='Old release',url='https://www.bea.gov/news/old',published_us=stamp-7*3600e6,observed_us=stamp,category='Economic release')]}
    result=svc.policy.evaluate('alice',None,stamp)
    assert result['release_news']['known_releases']==0
    svc.policy.workspace.close()


def test_malformed_local_cache_cannot_raise_inside_entry_context(tmp_path):
    import json
    p=tmp_path/'broken.json'
    for value in ([],{'items':[None]},{'items':[{'id':'missing fields'}]},
                  {'items':[],'sources':{'fed':None}}, {'items':[],'fetched_us':'not a time'}):
        p.write_text(json.dumps(value),encoding='utf-8')
        result=view(p,NOW)
        assert result['status']=='unavailable' and result['items']==[]


def test_enabled_release_protection_blocks_missing_feeds_but_remains_user_scoped():
    from gold_observatory.signal_policy import PolicySettings
    svc=service();settings=PolicySettings(news_guard=True,automatic_calendar=False,
        calendar_verified_until_us=NOW+2*86400e6).model_dump()
    svc.policy.write('alice',0,settings=settings,now=NOW)
    svc.policy.release_provider=lambda now:{'status':'unavailable','items':[]}
    svc.policy.write('bob',0,settings=PolicySettings(official_release_guard=False).model_dump(),now=NOW)
    result=svc.policy.evaluate('alice',None,NOW)
    assert result['status']=='blocked' and any('release feeds' in r for r in result['reasons'])
    assert svc.policy.evaluate('bob',None,NOW)['status']=='normal'
    svc.policy.workspace.close()


def test_live_fetch_is_observed_after_response_not_before_network_delay(tmp_path,monkeypatch):
    clock=[NOW]
    monkeypatch.setattr('gold_observatory.market_news.now_us',lambda:clock[0])
    def delayed(key):
        clock[0]+=10_000_000
        return RSS if key=='fed' else bea()
    result=refresh(tmp_path/'timed.json',delayed,providers=('fed','bea'))
    observed={r['provider_id']:r['observed_us'] for r in result['items']}
    assert observed=={'fed':NOW+10_000_000,'bea':NOW+20_000_000}
    assert result['checked_us']==NOW+20_000_000


def test_normal_mode_known_release_protection_needs_no_calendar_form():
    svc=service()
    svc.policy.release_provider=lambda now:{'status':'partial','items':[dict(title='Known official release',
      url='https://www.bea.gov/news',published_us=NOW-60e6,observed_us=NOW,category='Economic release')]}
    result=svc.policy.evaluate('new-normal-user',None,NOW)
    assert result['mode']=='normal' and result['status']=='blocked'
    assert any('Published release' in r for r in result['reasons'])
    assert not any('calendar review' in r.lower() or 'does not cover' in r for r in result['reasons'])
    svc.policy.workspace.close()
