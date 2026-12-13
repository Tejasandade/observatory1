"""Causal PAXG spot/perpetual inputs. Binance flow stays Binance flow."""
import numpy as np

MINUTE=60_000_000
PARENT=5*MINUTE
NAMES=([f'spot_return_{n}' for n in (1,3,5,15,60)]+[f'spot_range_{n}' for n in (5,15)]+
    ['spot_relative_volume_5']+[f'spot_taker_imbalance_{n}' for n in (1,3,5,15,60)]+
    ['spot_relative_trades_5','spot_zero_volume_15','lagged_price_ratio_bps','ratio_deviation_60']+
    [f'ratio_change_{n}' for n in (1,5,15,60)]+['return_difference_5','return_difference_15','return_correlation_60'])


def cross_vector(delta,spot,origin):
    """At parent+4m, only spot minutes ending <=parent+3m are allowed."""
    cutoff=origin+3*MINUTE
    i=int(np.searchsorted(delta['start_us'],cutoff));j=int(np.searchsorted(spot['start_us'],cutoff))
    d=delta[max(0,i-120):i];s=spot[max(0,j-120):j]
    if len(d)!=120 or len(s)!=120 or d['end_us'][-1]!=cutoff or s['end_us'][-1]!=cutoff:
        raise ValueError('Missing cross-market context')
    if not np.array_equal(d['start_us'],s['start_us']) or not (np.diff(s['start_us'])==MINUTE).all():
        raise ValueError('Unmatched cross-market minute grid')
    if not all(np.isfinite(a[k]).all() for a in (d,s) for k in ('open','high','low','close')):
        raise ValueError('Invalid cross-market price')
    if not (s['close']>0).all() or not (d['close']>0).all():raise ValueError('Nonpositive cross price')
    ref=s['close'][-1]
    result=[float((s['close'][-1]/s['open'][-n]-1)*1e4) for n in (1,3,5,15,60)]
    result += [float((s['high'][-n:].max()-s['low'][-n:].min())/ref*1e4) for n in (5,15)]
    result += [float(s['volume'][-5:].mean()/max(1e-12,s['volume'][-60:].mean()))]
    result += [float(2*s['taker_buy_base'][-n:].sum()/max(1e-12,s['volume'][-n:].sum())-1)
        if s['volume'][-n:].sum()>0 else 0. for n in (1,3,5,15,60)]
    result += [float(s['trades'][-5:].mean()/max(1e-12,s['trades'][-60:].mean())),
        float((s['volume'][-15:]==0).mean())]
    # USD/USDT quote difference is present: this is a ratio, not cash arbitrage premium.
    ratio=np.log(d['close']/s['close'])*1e4
    result += [float(ratio[-1]),float((ratio[-1]-ratio[-60:].mean())/max(.01,ratio[-60:].std()))]
    result += [float(ratio[-1]-ratio[-n-1]) for n in (1,5,15,60)]
    result += [float(((d['close'][-1]/d['open'][-n]-1)-(s['close'][-1]/s['open'][-n]-1))*1e4) for n in (5,15)]
    dr=np.diff(np.log(d['close'][-61:]));sr=np.diff(np.log(s['close'][-61:]))
    result += [float(np.corrcoef(dr,sr)[0,1]) if min(dr.std(),sr.std())>1e-12 else 0.]
    value=np.clip(np.asarray(result,dtype='float64'),-1e4,1e4)
    if len(value)!=len(NAMES) or not np.isfinite(value).all():raise ValueError('Invalid cross-market vector')
    return value


def chronos_context(delta,spot,origin):
    """64 native 5m time slots, masking the current full-body target as unknown.

    Returns target [64] plus six past-only covariates [6,64]. Prefix features
    use the same elapsed minutes in each historical slot. No future covariates.
    """
    start=origin-63*PARENT
    i=int(np.searchsorted(delta['start_us'],start));j=int(np.searchsorted(spot['start_us'],start))
    d=delta[i:i+319];s=spot[j:j+318]
    if len(d)!=319 or len(s)!=318 or not np.array_equal(d['start_us'],start+np.arange(319,dtype='int64')*MINUTE):
        raise ValueError('Missing Chronos Delta history')
    if not np.array_equal(s['start_us'],start+np.arange(318,dtype='int64')*MINUTE):
        raise ValueError('Missing Chronos spot history')
    offsets=np.arange(64)*5
    prefix=d[offsets[:,None]+np.arange(4)];sp=s[offsets[:,None]+np.arange(3)]
    target=np.empty(64,dtype='float32');target[:-1]=d['close'][np.arange(63)*5+4]-d['open'][np.arange(63)*5]
    target[-1]=np.nan
    volume=sp['volume'].sum(axis=1);buy=sp['taker_buy_base'].sum(axis=1)
    imbalance=np.divide(2*buy,volume,out=np.ones(64),where=volume>0)-1
    cov=np.stack([prefix['close'][:,-1]-prefix['open'][:,0],
        prefix['high'].max(axis=1)-prefix['low'].min(axis=1),
        sp['close'][:,-1]-sp['open'][:,0],imbalance,
        np.log(prefix['close'][:,2]/sp['close'][:,-1])*1e4,
        np.log1p(sp['quote_volume'].sum(axis=1))]).astype('float32')
    if not np.isfinite(target[:-1]).all() or not np.isfinite(cov).all():raise ValueError('Nonfinite Chronos context')
    return target,cov
