import copy,json
from types import SimpleNamespace
from pathlib import Path

import pytest
from pydantic import ValidationError
from gold_observatory.models import Event,Candle,digest
from gold_observatory.storage import Store
from gold_observatory.entry_baseline import build
from gold_observatory.entry_research import higher_direction,split_rows,peer_alignment,study
from gold_observatory.entry_results_api import historical_summary
from gold_observatory.economic_calendar import fomc_events,refresh,view,SOURCES
from gold_observatory.account_import import validate_export,mt5_export
from gold_observatory.signal_policy import trading_day
from gold_observatory.autonomous import AutonomousEngine
from test_signal_policy import NOW,profile,state,candidate,settings


def paper(ident='one',stage='paper_active',net=None):
    x=candidate()|dict(id=ident,stage=stage,family='break_retest',horizon='scalp',updated_us=NOW)
    x['paper']=dict(entry=100,entry_us=NOW,risk=1,additional_cost=.1,mfe=2,mae=-.5,cost_profile={'id':'fixed'},net_r=net)
    if net is not None:x['paper']['exit_us']=NOW+100
    return x


def test_forward_baseline_deduplicates_freezes_and_excludes_unknown(tmp_path):
    path=tmp_path/'journal.db';store=Store(str(path))
    store.save_autonomous(paper());store.save_autonomous(paper(stage='target_reached',net=2))
    store.save_autonomous(paper('two'));store.save_autonomous(paper('two','suspended',net=99))
    store.save_autonomous(candidate()|dict(id='watch',family='break_retest',horizon='scalp',stage='expired'))
    first=build(path,include_records=True);assert first['unique_setups']==3 and first['lifecycle_updates']==5
    assert first['summary']['total']==2 and first['summary']['resolved']==1 and first['summary']['unknown']==1
    assert first['summary']['mean_net_r']==2 and first['summary']['resolution_coverage']==.5
    store.save_autonomous(paper(stage='stopped',net=-1))
    frozen=build(path,cutoff=first['cutoff_seq'],include_records=True)
    assert frozen['source_checksum']==first['source_checksum'] and frozen['records']==first['records']
    assert build(path)['summary']['mean_net_r']==-1
    store.close()


def test_calendar_date_only_ranges_dst_source_failure_and_stale(tmp_path):
    html='<h4>2026 FOMC Meetings</h4><div class="fomc-meeting__month"><strong>November</strong></div><div class="fomc-meeting__date">2-3*</div>'
    rows=fomc_events(html,NOW)
    assert len(rows)==1 and rows[0]['end_us']-rows[0]['at_us']==2*86400e6 and rows[0]['precision']=='calendar_days'
    ics='BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20261103T133000Z\nSUMMARY:CPI\nEND:VEVENT\nEND:VCALENDAR'
    def fetch(url):return ics if url==SOURCES['bls'] else html
    path=tmp_path/'calendar.json';r=refresh(path,fetch,NOW)
    assert view(path,NOW)['healthy'] and len(r['events'])==2
    def failed(url):raise OSError('network down')
    r=refresh(path,failed,NOW+1000000)
    assert all(s['status']=='unavailable' for s in r['sources'].values()) and len(r['events'])==2
    assert not view(path,NOW+1000000)['healthy']
    refresh(path,fetch,NOW);assert not view(path,NOW+86401e6)['healthy']


def test_higher_context_excludes_future_stale_and_gapped_data():
    bars=[dict(start_us=i*3600e6,end_us=(i+1)*3600e6,close=100+i) for i in range(8)]
    assert higher_direction(bars,4*3600e6)==1
    changed=copy.deepcopy(bars);changed[-1]['close']=1
    assert higher_direction(changed,4*3600e6)==1
    assert higher_direction(bars,20*3600e6) is None
    bars[2]['start_us']+=1
    assert higher_direction(bars,4*3600e6) is None


def test_split_purges_crossing_outcomes_and_embargo():
    rows=[{'entry_us':1,'exit_us':9},{'entry_us':9,'exit_us':11},{'entry_us':10,'exit_us':12},{'entry_us':11,'exit_us':15}]
    assert split_rows(rows,0,10)==rows[:1]
    assert split_rows(rows,10,20,1)==rows[3:]


def test_research_registry_isolation_and_public_event_allowlist(tmp_path):
    store=Store(str(tmp_path/'live.db'))
    with pytest.raises(ValueError):AutonomousEngine(store,research_markets=['delta:ETHUSD'],metadata={'delta:ETHUSD':{}})
    store.close()
    with pytest.raises(ValidationError):Event(instrument='delta:ETHUSD',event_us=NOW,received_us=NOW,channel='research',payload=Candle(timeframe='1m',start_us=NOW-60e6,end_us=NOW,open=100,high=101,low=99,close=100,price_basis='venue_trades'))


def export(p=None,now=NOW):
    p=p or profile();raw={k:v for k,v in state(p).items() if k not in ('observed_us','trading_day','profile_hash')}
    return dict(schema_version=1,provider='account_export',account_ref='demo account',currency=p['currency'],observed_us=now,
                reset_day=trading_day(p,NOW),includes_floating_costs=True,includes_all_pending_risk=True,state=raw)


@pytest.mark.parametrize('changes',[{'currency':'EUR'},{'observed_us':NOW+1},{'observed_us':NOW-301e6},{'reset_day':'2020-01-01'},{'includes_floating_costs':False},{'includes_all_pending_risk':False}])
def test_account_exports_refuse_incomplete_stale_or_wrong_account_context(changes):
    with pytest.raises(ValueError):validate_export(export()|changes,profile(),NOW)


def test_import_observation_time_is_not_refreshed_and_account_binding_is_private(tmp_path):
    from gold_observatory.workspace_store import WorkspaceStore,WorkspaceError
    from gold_observatory.signal_policy import SignalPolicyStore
    w=WorkspaceStore(tmp_path/'workspace.db');p=profile();s=SignalPolicyStore(w);s.write('alice',0,settings=settings(p),now=NOW)
    normalized=validate_export(export(now=NOW-1000000),p,NOW)
    d=s.write('alice',1,account=('test',normalized['state']),now=NOW,account_observed_us=normalized['observed_us'],account_source=normalized['source'],account_ref_hash=normalized['account_ref_hash'])
    assert d['accounts']['test']['observed_us']==NOW-1000000
    assert s.read('bob')['accounts']=={}
    with pytest.raises(WorkspaceError):s.write('alice',2,account=('test',normalized['state']),now=NOW,account_ref_hash='different')
    w.close()


def test_read_only_mt5_adapter_never_calls_order_submission():
    class API:
        POSITION_TYPE_BUY=0;POSITION_TYPE_SELL=1;ORDER_TYPE_BUY=0;ORDER_TYPE_SELL=1
        ORDER_TYPE_BUY_LIMIT=2;ORDER_TYPE_BUY_STOP=4;ORDER_TYPE_SELL_LIMIT=3;ORDER_TYPE_SELL_STOP=5
        def account_info(self):return SimpleNamespace(login=42,server='Fixture',currency='USD',balance=100000,equity=100000)
        def positions_get(self):return [SimpleNamespace(type=0,sl=99,symbol='XAUUSD',volume=1,price_current=100)]
        def orders_get(self):return []
        def order_calc_profit(self,*args):return -10
        def order_send(self,*args):raise AssertionError('No order submission permitted')
    baselines={k:state()[k] for k in ('day_start_balance','day_start_equity','peak_eod_balance','peak_equity','trades_today','trading_days')}
    baselines['reset_day']=trading_day(profile(),NOW)
    result=mt5_export(API(),profile(),baselines,42,'Fixture',{'XAUUSD':2},lambda:NOW)
    assert result['state']['open_risk']==12 and result['state']['correlated_open_risk']==12
    assert result['provider']=='mt5_read_only' and result['state']['open_positions']==1
    with pytest.raises(ValueError):mt5_export(API(),profile(),baselines,99,'Fixture',{'XAUUSD':2},lambda:NOW)


def test_historical_report_checksum_required_and_never_promotes(tmp_path):
    path=tmp_path/'artifacts';path.mkdir()
    body={'cohorts':[{'instrument':'delta:PAXGUSD','entry_records':[{'private':'not returned'}]}],'promotion_allowed':False}
    checksum=digest(body);(path/'report.json').write_text(json.dumps(body|{'checksum':checksum}))
    (path/'entry-study-latest.json').write_text(json.dumps({'report':'artifacts/report.json','checksum':checksum}))
    r=historical_summary(tmp_path);assert r['status']=='available' and 'entry_records' not in r['cohorts'][0] and r['promotion_allowed'] is False
    (path/'report.json').write_text('{}');assert historical_summary(tmp_path)['status']=='unavailable'


@pytest.mark.parametrize('age,deadline_seconds',[(2,1),(6,120)])
def test_normal_candidate_delivery_refuses_elapsed_window_or_stale_quote(tmp_path,age,deadline_seconds):
    import asyncio
    from gold_observatory.telegram_alerts import TelegramAlerts,save_config
    path=tmp_path/'telegram.json';config=dict(token='fixture-only',enabled=True,enabled_since_us=NOW-1,owner_chat_ids=['1'],user_chat_ids={'alice':['1']});save_config(path,config)
    store=Store(str(tmp_path/'market.db'));clock=[NOW/1e6];calls=[]
    class API:
        def __init__(self,token):pass
        def call(self,*args):calls.append(args);return {'message_id':1}
    worker=TelegramAlerts(store,path,API,lambda:clock[0]);source=candidate()|{'entry_deadline_us':NOW+deadline_seconds*1000000}
    row=worker.signal_rows(source,config)[0]
    with store.db:worker.enqueue(row,config)
    clock[0]+=age;asyncio.run(worker.tick())
    assert not calls and worker.deliveries([row['id']])[row['id']][0]['status']=='cancelled'
    store.close()
