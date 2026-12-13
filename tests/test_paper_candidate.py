import copy
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from gold_observatory.models import Candle,Event,Quote,iso_us,digest
from gold_observatory.paper_candidate import (CandidateStore,MARKET,VERSION,hashes,summarize)
from gold_observatory.paper_candidate_service import CandidateService,verify,export_examples

BASE=iso_us('2026-10-05T00:00:00Z');MIN=60_000_000


def bar(i,frame='15m',o=100,h=105,l=95,c=100,received=None,**changes):
    size=(15 if frame=='15m' else 60)*MIN;end=BASE+(i+1)*size
    return Event(instrument=MARKET,channel='candles:'+frame,event_us=end,
        received_us=received or end+100_000,payload=Candle(timeframe=frame,start_us=end-size,end_us=end,
            open=o,high=h,low=l,close=c,complete=True,volume=100,volume_unit='contracts',price_basis='venue_trades'),**changes)


def protocol(tmp_path,maximum=100):
    p={'version':VERSION,'instrument':MARKET,'timeframe':'15m','registered_us':BASE,'entry_window_end_us':BASE+365*86400_000_000,
       'source_database':str(tmp_path/'source.sqlite3'),'code_hashes':hashes(),'tick_size':.01,
       'cost_profile':{'instrument':MARKET,'allowance':.1,'minimum_rr':1.5,'paper_enabled':True,'id':'frozen-cost'},
       'requirements':{'maximum_admissions':maximum,'minimum_resolved':95,'minimum_entry_days':60,
           'minimum_resolution_coverage':.95,'minimum_runtime_coverage':.95,'maximum_drawdown_r':10},
       'rules':{'fixture':'same structural engine and fixed 1h/cost filter'},'scope':'paper only'}
    p['checksum']=digest(p);path=tmp_path/'protocol.json';path.write_text(json.dumps(p),encoding='utf-8')
    return p,path


def context(now,news='at-admission'):
    return {'now_us':now,'blocked':None,'quote_fresh':True,'product':{'tick_size':.01,'available_us':BASE},
            'clock':{'status':'checked'},'news':{'captured':news}}


def fixture(tmp_path,higher=1,maximum=100):
    p,path=protocol(tmp_path,maximum);s=CandidateService(p['source_database'],lambda:{},path,tmp_path/'candidate.sqlite3')
    s.plan=p;s.store=CandidateStore(str(s.ledger_path));s.schema(s.store)
    now=BASE+5*60*MIN
    s.apply('session',{'now_us':now,'context':context(now),'protocol_checksum':p['checksum']})
    for i in range(20):s.apply('bootstrap',{'now_us':now,'event':bar(i).model_dump()})
    for i in range(1,5):
        close=50+higher*i
        s.apply('bootstrap',{'now_us':now+1_000_000,'event':bar(i,'1h',o=close,h=close+1,l=close-1,c=close).model_dump()})
    return s


def apply_event(s,event,news='at-admission',observed=None):
    now=observed or event.received_us
    s.apply('event',{'now_us':now,'event':event.model_dump(),'context':context(now,news)})


def confirm(s):
    apply_event(s,bar(20,o=95,h=97,l=94,c=96.5))
    apply_event(s,bar(21,o=96.5,h=98,l=96,c=97.2))
    return next(iter(s.coach.items.values()))


def quote(s,bid,*,delay=1_000_000,ask=None,news='at-admission',age=0):
    now=s.stamp+delay
    e=Event(instrument=MARKET,channel='candidate:archived-top-of-book',event_us=now-age,received_us=now,
            native_id=str(now),payload=Quote(bid=bid,ask=ask if ask is not None else bid+.02))
    apply_event(s,e,news)
    return next(iter(s.coach.items.values()),None)


def test_own_portfolio_freezes_context_and_reproduces_after_news_cache_changes(tmp_path):
    s=fixture(tmp_path);item=confirm(s);plan=copy.deepcopy(item['plan'])
    with patch('gold_observatory.signal_intelligence.entry_context',return_value={'uncaptured-cache':'old'}):
        item=quote(s,97.2)
    assert item['stage']=='paper_active' and item['plan']==plan
    assert item['candidate_policy']['allowed'] and s.coach.admissions==1
    assert item['context_checks']=={'captured':'at-admission'}
    quote(s,105.1,news='later release')
    row=json.loads(s.store.db.execute('SELECT body FROM autonomous_updates ORDER BY seq DESC LIMIT 1').fetchone()[0])
    assert row['stage']=='target_reached' and row['paper']['net_r']>0
    assert row['context_checks']=={'captured':'at-admission'}
    s.store.close()
    with patch('gold_observatory.signal_intelligence.entry_context',return_value={'uncaptured-cache':'new'}):
        proof=verify(s.ledger_path,s.plan_path)
    assert proof['verified'] and proof['updates_reproduced']>0 and not proof['source_journal_opened']


def test_conflicting_higher_frame_rejects_without_paper_admission_or_mutating_global_rules(tmp_path):
    s=fixture(tmp_path,higher=-1);item=confirm(s)
    original=copy.deepcopy(item['plan']);quote(s,97.2)
    assert not s.coach.items and s.coach.admissions==0
    row=json.loads(s.store.db.execute('SELECT body FROM autonomous_updates ORDER BY seq DESC LIMIT 1').fetchone()[0])
    assert row['stage']=='cancelled' and not row['paper'] and row['plan']==original
    s.store.close();assert verify(s.ledger_path,s.plan_path)['verified']


def test_later_hourly_revision_cannot_repair_missing_or_opposed_confirmation_context(tmp_path):
    s=fixture(tmp_path,higher=-1);item=confirm(s);frozen=copy.deepcopy(item['candidate_confirmation'])
    # Same past interval, received only after confirmation. It changes current
    # context but cannot rewrite the candidate's known-at-confirmation evidence.
    end=bar(4,'1h').payload.end_us
    apply_event(s,bar(4,'1h',o=200,h=201,l=199,c=200,received=s.stamp+1_000_000,ingest_revision=1))
    assert next(iter(s.coach.items.values()))['candidate_confirmation']==frozen
    quote(s,97.2);assert s.coach.admissions==0
    s.store.close()


def test_stale_quotes_entry_deadline_and_quote_gaps_never_create_reconstructed_wins(tmp_path):
    s=fixture(tmp_path);confirm(s)
    quote(s,97.2,age=6_000_000);assert s.coach.admissions==0
    item=quote(s,97.2);assert item['stage']=='paper_active'
    quote(s,105.1,delay=16_000_000)
    report=summarize(s.store,s.plan,s.stamp,{'covered_us':0})
    assert report['summary']['unknown']==1 and report['summary']['resolved']==0
    assert report['probability'] is None and not report['trading_reliability_established']
    s.store.close();assert verify(s.ledger_path,s.plan_path)['verified']


def test_restart_preserves_prior_admission_as_unknown_and_never_resumes_it(tmp_path):
    s=fixture(tmp_path);confirm(s);quote(s,97.2)
    now=s.stamp+MIN
    s.apply('session',{'now_us':now,'context':context(now),'protocol_checksum':s.plan['checksum']})
    assert not s.coach.items
    report=summarize(s.store,s.plan,now,{'covered_us':0})
    assert report['summary']['total']==1 and report['summary']['unknown']==1
    s.store.close();assert verify(s.ledger_path,s.plan_path)['verified']


def test_source_history_cannot_create_an_entry_and_protocol_tampering_fails(tmp_path):
    s=fixture(tmp_path)
    apply_event(s,bar(20,o=95,h=97,l=94,c=96.5,historical=True))
    assert not s.coach.items
    s.store.close()
    raw=json.loads(s.plan_path.read_text());raw['cost_profile']['allowance']=0
    s.plan_path.write_text(json.dumps(raw))
    with pytest.raises(ValueError,match='checksum'):verify(s.ledger_path,s.plan_path)


def test_changed_input_or_unfinished_input_cannot_receive_a_reproduction_proof(tmp_path):
    s=fixture(tmp_path);s.store.db.execute('UPDATE candidate_inputs SET applied=0 WHERE seq=1');s.store.db.commit()
    with pytest.raises(ValueError,match='unfinished'):verify(s.ledger_path,s.plan_path)
    s.store.db.execute('UPDATE candidate_inputs SET applied=1,body=? WHERE seq=1',('{}',));s.store.db.commit()
    with pytest.raises(ValueError,match='chain'):verify(s.ledger_path,s.plan_path)
    s.store.close()


def test_no_early_research_pass_from_a_small_positive_sample(tmp_path):
    s=fixture(tmp_path);confirm(s);quote(s,97.2);quote(s,105.1)
    report=summarize(s.store,s.plan,s.stamp,{'covered_us':s.stamp-BASE})
    assert report['summary']['mean_net_r']>0
    assert report['validation']['status']=='not_established' and report['daily_mean_interval'] is None
    assert not report['execution_enabled'] and not report['promotion_allowed']
    s.store.close()


def test_expired_entry_window_cannot_be_filled_by_a_new_quote(tmp_path):
    s=fixture(tmp_path);confirm(s)
    quote(s,97.2,delay=121_000_000)
    assert s.coach.admissions==0 and not s.coach.items
    s.store.close();assert verify(s.ledger_path,s.plan_path)['verified']


def test_expensive_quote_is_rejected_after_other_base_entry_checks(tmp_path):
    s=fixture(tmp_path)
    # A declared fixture cost/threshold lets the base geometry pass while the
    # candidate's separate 25% cost/risk condition fails.
    s.plan['cost_profile'].update(allowance=1.25,minimum_rr=.5)
    confirm(s);quote(s,97.2)
    assert s.coach.admissions==0 and not s.coach.items
    last=json.loads(s.store.db.execute('SELECT body FROM autonomous_updates ORDER BY seq DESC LIMIT 1').fetchone()[0])
    assert last['candidate_policy']['cost_to_price_risk']>.25 and last['stage']=='cancelled'
    s.store.close()


def test_fixed_admission_sample_stops_new_setups_without_closing_the_final_path_early(tmp_path):
    s=fixture(tmp_path,maximum=1);confirm(s);item=quote(s,97.2)
    assert s.coach.admissions==1 and item['stage']=='paper_active'
    quote(s,105.1);assert s.coach.admissions==1
    count=s.store.db.execute('SELECT COUNT(*) FROM autonomous_updates').fetchone()[0]
    apply_event(s,bar(22,o=93,h=95,l=92,c=94.5))
    assert not s.coach.items or all(x.get('paper') for x in s.coach.items.values())
    assert s.store.db.execute('SELECT COUNT(*) FROM autonomous_updates').fetchone()[0]==count
    s.store.close();assert verify(s.ledger_path,s.plan_path)['verified']


def test_export_uses_frozen_features_and_keeps_interrupted_labels_unknown(tmp_path):
    s=fixture(tmp_path);confirm(s);quote(s,97.2);quote(s,105.1,delay=16_000_000)
    s.store.close();path=tmp_path/'examples.json'
    result=export_examples(s.ledger_path,path,s.plan_path)
    body=json.loads(path.read_text());example=body['examples'][0]
    assert result['examples']==1 and not result['fit_performed']
    assert example['net_r'] is None and example['target_before_stop'] is None and example['profitable'] is None
    assert example['features']['primary']['available_us']<=example['features']['higher']['cutoff_us']<example['entry_us']
    with pytest.raises(FileExistsError):export_examples(s.ledger_path,path,s.plan_path)


def test_recomputed_protocol_checksum_cannot_relabel_an_existing_ledger(tmp_path):
    s=fixture(tmp_path);s.store.close()
    changed=json.loads(s.plan_path.read_text());changed['cost_profile']['allowance']=0
    changed['checksum']=digest({k:v for k,v in changed.items() if k!='checksum'})
    s.plan_path.write_text(json.dumps(changed))
    with pytest.raises(ValueError,match='binding'):verify(s.ledger_path,s.plan_path)
