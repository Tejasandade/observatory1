import copy
import csv
import io

import numpy as np
import pytest

from gold_observatory.aggtrade_features import ACTIVITY_NAMES, SIDE_NAMES, BIN, feature_month
from gold_observatory.aggtrade_history import DTYPE, month_bounds, parse_rows
from gold_observatory.aggtrade_study import CONFIG, assessment, predict_logistic
from gold_observatory.historical_direction import folds, iso_us, split

START = iso_us('2026-06-01T00:00:00Z')
END = START+600_000_000


def line(identifier, seconds, price=100, quantity=1, maker='False'):
    return [str(identifier), str(price), str(quantity), str(identifier*2), str(identifier*2+1),
            str(START+int(seconds*1e6)), maker, 'True']


def spot_from(bins):
    rows=np.zeros(len(bins)//6,dtype=[('start_us','i8'),('end_us','i8')]+
        [(n,'f8') for n in ('volume','taker_buy_base','quote_volume')])
    rows['start_us']=bins['start_us'][::6];rows['end_us']=rows['start_us']+60_000_000
    for name,source in [('volume','quantity'),('taker_buy_base','buy_quantity'),('quote_volume','quote_quantity')]:
        rows[name]=bins[source].reshape(-1,6).sum(axis=1)
    return rows


def test_buyer_maker_conversion_counts_aggregate_prints_and_tracks_gaps():
    bins,audit=parse_rows([line(1,1,quantity=2,maker='False'),line(2,2,quantity=3,maker='True'),line(4,12)],START,END)
    assert bins['quantity'][0]==5 and bins['buy_quantity'][0]==2
    assert bins['aggregate_count'][0]==2  # Not the first/last execution-ID range.
    assert audit['sequence_gaps']==1 and bins['sequence_gaps'][1]==1
    assert bins['square_quantity'][0]==13


@pytest.mark.parametrize('bad', [
    lambda r: [*r[:5],str(START//1000),*r[6:]],
    lambda r: [*r[:1],'nan',*r[2:]],
    lambda r: [*r[:2],'-1',*r[3:]],
    lambda r: [*r[:6],'unknown',*r[7:]],
])
def test_bad_units_values_and_side_are_rejected(bad):
    with pytest.raises(ValueError):parse_rows([bad(line(1,1))],START,END)


def test_duplicate_and_reversed_rows_fail_instead_of_deduplication():
    with pytest.raises(ValueError,match='Duplicate'):
        parse_rows([line(1,1),line(1,1)],START,END)
    with pytest.raises(ValueError,match='timestamps'):
        parse_rows([line(1,2),line(2,1)],START,END)


def test_features_use_fixed_cutoff_and_distinguish_activity_from_side():
    rows=[line(1,200,price=100,quantity=1),line(2,210,price=101,quantity=3,maker='True')]
    bins,_=parse_rows(rows,START,END);spot=spot_from(bins)
    data,audit=feature_month(bins,spot)
    assert data['activity'].shape==(2,len(ACTIVITY_NAMES))==(2,9)
    assert data['side'].shape==(2,len(SIDE_NAMES))==(2,6)
    assert data['activity'][0,0]==pytest.approx(100)
    assert data['side'][0,0]==pytest.approx(-.5)
    assert data['side'][0,1]==pytest.approx(.625)
    assert data['eligible'][0]
    later=copy.deepcopy(bins)
    for name in ('quantity','buy_quantity','quote_quantity','first_price','last_price'):
        later[name][23:]=999999
    later['aggregate_count'][23:]=999
    changed,_=feature_month(later,spot)
    assert np.array_equal(changed['activity'][0],data['activity'][0])
    assert np.array_equal(changed['side'][0],data['side'][0])
    assert changed['eligible'][0]==data['eligible'][0]


def test_reconciliation_only_reads_three_past_minutes_and_gaps_exclude_prefixes():
    bins,_=parse_rows([line(1,1),line(3,20)],START,END)
    spot=spot_from(bins)
    data,audit=feature_month(bins,spot)
    assert not data['eligible'][0] and audit['prefix_sequence_gap_origins']==1
    bins['sequence_gaps'][:]=0
    spot['volume'][0]+=1
    data,audit=feature_month(bins,spot)
    assert not data['eligible'][0] and audit['prefix_volume_mismatches']['quantity']==1
    with pytest.raises(ValueError):feature_month(bins[:29],spot)


def test_month_bounds_and_optional_header_are_explicit():
    start,end=month_bounds('2026-06')
    assert start==START and end-start==30*86_400_000_000
    header=['agg_trade_id','price','quantity','first_trade_id','last_trade_id','transact_time','is_buyer_maker','is_best_match']
    bins,audit=parse_rows([header,line(1,1)],START,END)
    assert audit['aggregate_rows']==1


def test_future_test_labels_cannot_choose_model_or_temperature(monkeypatch):
    import gold_observatory.aggtrade_study as module
    monkeypatch.setattr(module,'headroom',lambda:None)
    rng=np.random.default_rng(23);x=rng.normal(size=(400,104))
    y=np.where(x[:,0]>.2,2,np.where(x[:,0]<-.2,0,1)).astype('int8')
    parts={'fit':np.arange(250),'calibration':np.arange(250,325),'test':np.arange(325,400)}
    before,meta=predict_logistic(x,y,parts,104)
    later=y.copy();later[parts['test']]=(later[parts['test']]+1)%3
    after,new_meta=predict_logistic(x,later,parts,104)
    assert np.array_equal(before,after) and meta==new_meta
    assert np.allclose(before.sum(axis=1),1) and not meta['exported']


def test_chronological_partitions_have_purged_label_ends():
    origin=np.arange(iso_us('2026-04-01T00:00:00Z'),iso_us(CONFIG['test_end']),300_000_000,dtype='int64')
    data=dict(origins=origin,label_ends=origin+600_000_000)
    windows=folds(CONFIG)
    assert len(windows)==9
    for window in windows:
        parts=split(data,window)
        assert data['label_ends'][parts['fit']].max()<data['origins'][parts['calibration']].min()
        assert data['label_ends'][parts['calibration']].max()<data['origins'][parts['test']].min()


def test_high_accuracy_without_advantage_over_matched_control_cannot_pass():
    n=600;y=np.arange(n)%2*2
    p=np.full((n,3),.005);p[np.arange(n),y]=.99
    origin=START+(np.arange(n)//30)*86_400_000_000+(np.arange(n)%30)*300_000_000
    values=dict(origins=origin,targets=y,candidate=p,price_control=p,timing_control=p,
                training_frequency=np.tile([.49,.02,.49],(n,1)))
    result=assessment(values)
    assert result['accuracy']==1 and result['selected_calls']==600
    assert not result['historical_criteria_passed'] and not result['live_reliability_established']
    assert any('timing_control' in reason for reason in result['reasons'])
