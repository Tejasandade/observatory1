from types import SimpleNamespace
from gold_observatory.storage import Store
from gold_observatory.setup_alerts import SetupAlerts
from gold_observatory.telegram_alerts import message
from gold_observatory.access import allowed_write
from gold_observatory.data_coverage import interval_coverage
from gold_observatory.trade_flow import TradeFlow
from test_autonomous import BASE


def test_opt_in_transition_baseline_restart_and_account_isolation():
    store=Store(':memory:');alerts=SetupAlerts(store)
    state={'id':'a','instrument':'delta:PAXGUSD','timeframe':'1m','stage':'watching','reason':'Wait'}
    entry=SimpleNamespace(items={'a':{'label':'My level','lower':99,'upper':100,'timeframe':'1m'}},states={'a':state})
    auto=SimpleNamespace(items={});engine=SimpleNamespace(latest={})
    body={'source':'thesis','source_id':'a','approach_distance':0}
    owner=alerts.create(body,'owner',state);client=alerts.create(body,'client',state)
    alerts.observe(entry,auto,engine,BASE)
    assert alerts.notifications()==[]
    state.update(stage='reclaimed',reason='Closed reclaim')
    alerts.observe(entry,auto,engine,BASE+1)
    assert len(alerts.notifications('owner'))==len(alerts.notifications('client'))==1
    alerts.observe(entry,auto,engine,BASE+2)
    assert len(alerts.notifications())==2
    restarted=SetupAlerts(store);state.update(stage='confirmed')
    restarted.observe(entry,auto,engine,BASE+3)
    assert len(alerts.notifications())==2  # no retrospective transition after restart
    state.update(stage='invalidated',reason='Stop crossed')
    restarted.observe(entry,auto,engine,BASE+4)
    assert len(alerts.notifications())==4
    assert not restarted.delete(owner['id'],'client')
    assert restarted.delete(client['id'],'client')
    text=message(alerts.notifications('owner')[0])
    assert 'https://app.candlex.world/' in text and 'invalidated' in text.lower()
    store.close()


def test_coverage_preserves_absence_and_real_zero_side():
    store=Store(':memory:');TradeFlow(store)
    row=interval_coverage(store,'delta:PAXGUSD',BASE,BASE+60_000_000,100)
    assert row['buy'] is None and row['split_status']=='unavailable'
    assert 'total volume only' in row['reasons'][0]
    store.db.execute('INSERT INTO chart_trade_receipts VALUES(?,?,?,?,?,?,?,?,?)',('x','delta:PAXGUSD',1,BASE+1,BASE+1,100,5,'buy',BASE+1))
    row=interval_coverage(store,'delta:PAXGUSD',BASE,BASE+60_000_000,100)
    assert row['buy']==5 and row['sell']==0 and row['total_volume']==100
    assert row['split_status']=='captured_unverified'
    store.close()


def test_roles_allow_research_and_owned_watches_only():
    assert allowed_write('viewer','POST','/api/replay')
    assert not allowed_write('viewer','POST','/api/setup-watches')
    assert allowed_write('trader','POST','/api/setup-watches')
    assert not allowed_write('trader','PUT','/api/autonomous/cost-profile')


def test_finished_independent_watch_uses_last_journalled_state():
    from gold_observatory.autonomous import AutonomousEngine
    store=Store(':memory:');auto=AutonomousEngine(store);alerts=SetupAlerts(store)
    source={'id':'finished','instrument':'delta:PAXGUSD','timeframe':'4h','family':'test','horizon':'swing',
            'stage':'candidate','reason':'Waiting','created_us':BASE,'updated_us':BASE}
    watch=alerts.create({'source':'independent','source_id':'finished','approach_distance':0},'client',source)
    auto.items[source['id']]=source
    source.update(stage='expired',reason='Entry window elapsed',updated_us=BASE+1)
    store.save_autonomous(source)
    auto.items.clear()  # same removal performed by the independent clock
    alerts.observe(SimpleNamespace(items={},states={}),auto,SimpleNamespace(latest={}),BASE+2)
    result=alerts.notifications('client')
    assert len(result)==1 and result[0]['stage']=='expired'
    assert watch['label']=='test' and watch['timeframe']=='4h'
    alerts.observe(SimpleNamespace(items={},states={}),auto,SimpleNamespace(latest={}),BASE+3)
    assert len(alerts.notifications('client'))==1
    store.close()
