import json
import pytest
from gold_observatory import event_awareness as ea
from gold_observatory.models import iso_us

NOW=iso_us('2026-11-02T14:50:00Z')
AT=iso_us('2026-11-02T15:00:00Z')
HTML='<table><tr><th>Month</th><th>Manufacturing</th><th>Services</th></tr><tr><td>November 2026</td><td>2</td><td>4</td></tr><tr><td>December 2026</td><td>1</td><td>3*</td></tr></table>'
ICS='BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;VALUE=DATE-TIME:20261125T133000Z\r\nSUMMARY:Personal Income and\r\n  Outlays\r\nEND:VEVENT\r\nEND:VCALENDAR'

def test_explicit_ism_dates_and_dst_not_guessed():
    rows=ea.ism_events(HTML,NOW)
    assert rows[0]['at_us']==AT
    assert len(rows)==4 and rows[1]['at_us']==iso_us('2026-11-04T15:00:00Z')
    july=ea.ism_events(HTML.replace('November','July'),iso_us('2026-07-01T00:00:00Z'))
    assert july[0]['at_us']==iso_us('2026-07-02T14:00:00Z')
    with pytest.raises(ValueError):ea.ism_events('<p>No table</p>',NOW)

def test_cache_unfolds_bea_and_marks_failed_or_stale_sources(tmp_path):
    path=tmp_path/'cache.json'
    body=ea.refresh(path,lambda url:ICS if url==ea.SOURCES['bea'] else HTML,NOW)
    assert len(body['events'])==5
    assert next(r for r in body['events'] if r['provider']=='bea')['title']=='Personal Income and Outlays'
    base={'events':[],'sources':{}}
    view=ea.calendar_view(NOW,path,base)
    assert view['healthy'] and all(e['schedule_current'] for e in view['events'])
    assert not ea.calendar_view(NOW+86401e6,path,base)['healthy']
    def fail(url):raise OSError('offline')
    ea.refresh(path,fail,NOW+60e6)
    view=ea.calendar_view(NOW+60e6,path,base)
    assert view['events'] and not any(e['schedule_current'] for e in view['events'])
    assert not ea.awareness(NOW+60e6,view,{})['notices']

@pytest.mark.parametrize('body',[[],{}, {'version':ea.VERSION,'updated_us':NOW,'sources':{'ism':None},'events':[]},
    {'version':ea.VERSION,'updated_us':NOW,'sources':{},'events':[None]},
    {'version':ea.VERSION,'updated_us':NOW,'sources':{'ism':{'status':'current','fetched_us':'bad'}},'events':[]}])
def test_corrupt_cache_fails_closed(tmp_path,body):
    path=tmp_path/'bad.json';path.write_text(json.dumps(body))
    assert ea.load(path)=={'sources':{},'events':[]}

def test_notice_phases_and_published_observation_are_causal():
    event={'provider':'ism','title':'ISM Manufacturing PMI','at_us':AT,'source':ea.SOURCES['ism'],'schedule_current':True}
    cal={'events':[event]}
    def notices(now,news=None):return ea.awareness(now,cal,news or {})['notices']
    assert notices(AT-601e6)==[]
    assert notices(NOW)[0]['phase']=='upcoming'
    assert notices(AT)[0]['phase']=='scheduled_now'
    assert notices(AT+301e6)==[]
    event['end_us']=AT+86400e6;event['precision']='calendar_days'
    assert notices(AT+301e6)[0]['phase']=='date_window'
    event['schedule_current']=False
    news={'status':'current','items':[{'id':'release','title':'Official release','url':'https://www.bea.gov/news/test','published_us':AT,'observed_us':AT+30e6,'category':'Economic release'}]}
    assert notices(AT+29e6,news)==[]
    assert notices(AT+31e6,news)[0]['phase']=='published'
    assert notices(AT+1000e6,news)==[]
    news['status']='stale';assert notices(AT+31e6,news)==[]

def test_transport_and_response_budget(monkeypatch):
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def geturl(self):return 'https://untrusted.example/calendar'
        def read(self,n):raise AssertionError('Do not consume an unexpected host')
    monkeypatch.setattr(ea.urllib.request,'urlopen',lambda req,timeout:Response())
    with pytest.raises(ValueError,match='redirect'):ea.fetch(ea.SOURCES['bea'])
