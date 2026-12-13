"""Bounded, causal class-frequency adaptation of an existing distribution."""
from collections import deque
import math

DAY = 86_400_000_000


class CandleCalibration:
    def __init__(self, window_days=7, strength=200., minimum=128, maximum=4096):
        self.window=window_days*DAY;self.strength=strength;self.minimum=minimum;self.maximum=maximum
        self.rows=deque();self.last_us=-1

    @staticmethod
    def probabilities(p):
        if len(p)!=3 or any(not math.isfinite(v) or v<0 or v>1 for v in p) or abs(sum(p)-1)>1e-6:
            raise ValueError('Require three probabilities summing to one')

    def observe(self, probabilities, actual, end_us, observed_us):
        self.probabilities(probabilities)
        if actual not in (0,1,2) or observed_us<end_us or observed_us<self.last_us:
            raise ValueError('Outcomes must be observed after close in receipt order')
        self.rows.append((observed_us,tuple(probabilities),actual));self.last_us=observed_us
        while len(self.rows)>self.maximum:self.rows.popleft()

    def predict(self, probabilities, now):
        self.probabilities(probabilities)
        if now<self.last_us:raise ValueError('Future outcomes cannot enter a past issue')
        while self.rows and self.rows[0][0]<now-self.window:self.rows.popleft()
        n=len(self.rows)
        if n<self.minimum:return list(probabilities)
        expected=[0.,0.,0.];counts=[0.,0.,0.]
        for _,p,y in self.rows:
            counts[y]+=1
            for j in range(3):expected[j]+=p[j]
        ratios=[]
        for j in range(3):
            mean=expected[j]/n
            rate=(counts[j]+self.strength*mean)/(n+self.strength)
            ratios.append(max(.5,min(2.,rate/max(1e-9,mean))))
        q=[max(1e-9,p)*r for p,r in zip(probabilities,ratios)];total=sum(q)
        return [v/total for v in q]
