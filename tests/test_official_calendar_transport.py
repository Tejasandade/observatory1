import json
import pytest

from gold_observatory.models import iso_us
from gold_observatory.signal_intelligence import parse_calendar
from gold_observatory import market_news, economic_calendar


@pytest.mark.parametrize('module,url', [
    (market_news, market_news.SOURCES['bls']['url']),
    (economic_calendar, economic_calendar.SOURCES['bls']),
])
def test_official_bls_transport_identifies_candlex_and_requests_supported_content(monkeypatch, module, url):
    class Response:
        def __enter__(self):return self
        def __exit__(self, *args):pass
        def geturl(self):return url
        def read(self, limit):
            assert limit <= 1_000_001
            return b'official source fixture'
    def open_(request, timeout):
        assert request.full_url == url
        assert 'Mozilla/5.0' in request.get_header('User-agent')
        assert 'Candlex/1.0' in request.get_header('User-agent')
        assert request.get_header('Accept') and timeout <= 12
        return Response()
    monkeypatch.setattr(module.urllib.request, 'urlopen', open_)
    assert (module.fetch('bls') if module is market_news else module.fetch(url)) == 'official source fixture'


def ics(stamp):
    return 'BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART;TZID=US-Eastern:' + stamp + '\nSUMMARY:BLS release\nEND:VEVENT\nEND:VCALENDAR'


@pytest.mark.parametrize('stamp,now,expected', [
    ('20261103T083000', '2026-11-02T00:00:00Z', '2026-11-03T13:30:00Z'),
    ('20260715T083000', '2026-07-01T00:00:00Z', '2026-07-15T12:30:00Z'),
])
def test_bls_alias_uses_new_york_daylight_rules_without_loosening_user_imports(stamp, now, expected):
    with pytest.raises(ValueError, match='timezone'):
        parse_calendar(ics(stamp), iso_us(now))
    rows = parse_calendar(ics(stamp), iso_us(now), timezone_aliases={'US-Eastern':'America/New_York'})
    assert rows[0]['at_us'] == iso_us(expected)


def test_alias_does_not_allow_ambiguous_dst_release_times():
    with pytest.raises(ValueError, match='Ambiguous'):
        parse_calendar(ics('20261101T013000'), iso_us('2026-11-01T00:00:00Z'),
                       timezone_aliases={'US-Eastern':'America/New_York'})


def test_source_specific_alias_restores_scheduled_events_without_inventing_fomc_times(tmp_path):
    html = '<h4>2026 FOMC Meetings</h4><div class="fomc-meeting__month">November</div><div class="fomc-meeting__date">4-5</div>'
    result = economic_calendar.refresh(tmp_path/'calendar.json',
        lambda url: ics('20261103T083000') if url == economic_calendar.SOURCES['bls'] else html,
        iso_us('2026-11-02T00:00:00Z'))
    assert all(s['status'] == 'current' for s in result['sources'].values())
    bls = next(e for e in result['events'] if e['provider'] == 'bls')
    fomc = next(e for e in result['events'] if e['provider'] == 'fomc')
    assert bls['at_us'] == iso_us('2026-11-03T13:30:00Z')
    assert fomc['precision'] == 'calendar_days' and fomc['end_us'] > fomc['at_us']


def test_bad_cached_calendar_is_unavailable_instead_of_crashing_the_entry_engine(tmp_path):
    path=tmp_path/'bad.json'
    for body in ([], {'events':[None],'sources':{}}, {'events':[],'sources':{'bls':None}},
                 {'events':[],'sources':{'bls':{'status':'current','fetched_us':'bad'}}},
                 {'events':[],'sources':{},'updated_us':'bad'}):
        path.write_text(json.dumps(body),encoding='utf-8')
        result=economic_calendar.view(path,iso_us('2026-11-02T00:00:00Z'))
        assert not result['healthy'] and result['events']==[]


def test_calendar_observation_time_follows_network_response(tmp_path,monkeypatch):
    now=iso_us('2026-11-02T00:00:00Z');clock=[now]
    monkeypatch.setattr(economic_calendar,'now_us',lambda:clock[0])
    def fetch(url):
        clock[0]+=10_000_000
        if url==economic_calendar.SOURCES['bls']:return ics('20261103T083000')
        return '<h4>2026 FOMC Meetings</h4><div class="fomc-meeting__month">November</div><div class="fomc-meeting__date">4-5</div>'
    result=economic_calendar.refresh(tmp_path/'timed.json',fetch)
    assert result['sources']['bls']['fetched_us']==now+10_000_000
    assert result['sources']['fomc']['fetched_us']==now+20_000_000
    assert result['updated_us']==now+20_000_000
