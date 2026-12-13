"""A supervised distribution of intact native candle paths; no order authority.

One conditional forest weights earlier observed paths. Candle colour and all
future closes therefore come from the same distribution, rather than unrelated
direction and line-drawing models. No missing bars or trade sides are invented.
"""
import math

VERSION='native-distribution-forest-v1'
CONTEXT=96
SEQUENCE=24
HORIZON=6
CHANNELS=('gap','body','range','location','relative_volume')
FEATURE_NAMES=[f'lag_{lag}_{name}' for lag in range(SEQUENCE-1,-1,-1) for name in CHANNELS]+[
    f'bars_{n}_{name}' for n in (4,16,64,96) for name in ('return','range','efficiency','volatility','relative_volume')]+[
    'hour_sin','hour_cos','week_sin','week_cos']


def features(rows,period):
    if len(rows)!=CONTEXT or period<=0:return None
    for i,r in enumerate(rows):
        try:
            o,h,l,c,v=(float(r[k]) for k in ('open','high','low','close','volume'))
            if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:return None
            if v==0 and not o==h==l==c:return None
            if r['end_us']-r['start_us']!=period or i and rows[i-1]['end_us']!=r['start_us']:return None
        except (KeyError,TypeError,ValueError):return None
    mark=float(rows[-1]['close'])
    changes=[float(b['close'])-float(a['close']) for a,b in zip(rows,rows[1:])]
    ranges=[max(float(b['high'])-float(b['low']),abs(float(b['high'])-float(a['close'])),abs(float(b['low'])-float(a['close']))) for a,b in zip(rows[-33:],rows[-32:])]
    scale=max(mark*1e-7,sum(ranges)/len(ranges));volume=sum(float(r['volume']) for r in rows)/CONTEXT
    values=[]
    for i in range(CONTEXT-SEQUENCE,CONTEXT):
        r=rows[i];span=float(r['high'])-float(r['low'])
        values.extend([(float(r['open'])-float(rows[i-1]['close']))/scale,
            (float(r['close'])-float(r['open']))/scale,span/scale,
            (float(r['close'])-float(r['low']))/max(scale*.01,span)-.5,
            math.log1p(float(r['volume'])/max(1.,volume))])
    for n in (4,16,64,96):
        w=rows[-n:];d=changes[-n+1:];move=mark-float(w[0]['open'])
        values.extend([move/(scale*math.sqrt(n)),(max(float(r['high']) for r in w)-min(float(r['low']) for r in w))/(scale*math.sqrt(n)),
            move/max(scale*.01,sum(abs(x) for x in d)),math.sqrt(sum(x*x for x in d)/len(d))/scale,
            math.log1p(sum(float(r['volume']) for r in w)/max(1.,n*volume))])
    origin=int(rows[-1]['end_us']);hour=(origin%86_400_000_000)/86_400_000_000*2*math.pi
    week=((origin//60_000_000+3*1440)%10080)/10080*2*math.pi
    values.extend([math.sin(hour),math.cos(hour),math.sin(week),math.cos(week)])
    return dict(values=[max(-100.,min(100.,x)) for x in values],mark=mark,scale=scale,origin_us=origin)


def target(rows,origin,period,mark,scale):
    """The first future bar may already have opened; score the SECOND colour."""
    if len(rows)!=HORIZON or any(r['start_us']!=origin+i*period or r['end_us']!=origin+(i+1)*period for i,r in enumerate(rows)):
        raise ValueError('Require a contiguous six-native-close target')
    for r in rows:
        o,h,l,c,v=(float(r[k]) for k in ('open','high','low','close','volume'))
        if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0 or v==0 and not o==h==l==c:
            raise ValueError('Invalid native target')
    opening=float(rows[1]['open']);close=float(rows[1]['close'])
    label=2 if close>opening else 0 if close<opening else 1
    return [(opening-mark)/scale,*[(float(r['close'])-mark)/scale for r in rows]],label


def class_temperature(p,t):
    import numpy as np
    values=np.power(np.maximum(p,1e-12),1/t);values=np.where(p>0,values,0.)
    return values/values.sum(axis=-1,keepdims=True)


class DistributionForest:
    def __init__(self,**parameters):self.parameters=parameters

    def fit(self,x,paths,labels):
        import numpy as np
        from sklearn.ensemble import ExtraTreesRegressor
        # Each horizon has comparable variance; next body has an explicit loss.
        norm=np.sqrt([2,1,2,3,4,5,6])
        outputs=np.column_stack([paths/norm,2*(paths[:,2]-paths[:,0])])
        self.model=ExtraTreesRegressor(**self.parameters).fit(x,outputs)
        self.paths=np.asarray(paths,dtype='float32');self.labels=np.asarray(labels,dtype='int8')
        leaves=self.model.apply(x);self.members=[]
        for j in range(leaves.shape[1]):
            order=np.argsort(leaves[:,j],kind='stable');values=leaves[order,j];cuts=np.r_[0,np.flatnonzero(np.diff(values))+1,len(order)]
            self.members.append({int(values[a]):order[a:b] for a,b in zip(cuts[:-1],cuts[1:])})
        return self

    def weights(self,leaf,temperature=1.):
        import numpy as np
        w=np.zeros(len(self.paths))
        for node,members in zip(leaf,self.members):
            ids=members[int(node)];w[ids]+=1/(len(ids)*len(self.members))
        raw=np.bincount(self.labels,weights=w,minlength=3)
        desired=class_temperature(raw,temperature)
        tilted=w*np.divide(desired,raw,out=np.zeros(3),where=raw>0)[self.labels]
        strength=1.
        while 1/max(1e-12,float(tilted@tilted))<32 and strength>1/128:
            strength/=2;tilted=(1-strength)*w+strength*w*np.divide(desired,raw,out=np.zeros(3),where=raw>0)[self.labels]
        tilted/=tilted.sum()
        return tilted,np.bincount(self.labels,weights=tilted,minlength=3)


def sample_paths(paths,weights,count=64):
    """Fixed stratified quadrature; all seven coordinates share donor indices."""
    import numpy as np
    ids=np.searchsorted(np.cumsum(weights),(np.arange(count)+.5)/count,side='left')
    return paths[np.minimum(ids,len(paths)-1)]


def path_metrics(samples,truth,padding=0.):
    import numpy as np
    closes=samples[:,1:];actual=np.asarray(truth)[1:]
    low,median,high=np.quantile(closes,[.1,.5,.9],axis=0);low-=padding;high+=padding
    distance=np.linalg.norm(closes-actual,axis=1).mean()
    pair=np.linalg.norm(closes[:,None,:]-closes[None,:,:],axis=2).mean()
    # Empirical energy score of the same 64-path quadrature for both controls.
    return dict(energy=float(distance-.5*pair),band_score=float(np.mean(high-low+10*np.maximum(0,low-actual)+10*np.maximum(0,actual-high))),
        joint_coverage=float(np.all((actual>=low)&(actual<=high))),width=float(np.mean(high-low)),
        mae=float(np.mean(abs(actual-median))),exceedance=float(max(0.,np.max(low+padding-actual),np.max(actual-(high-padding)))))
