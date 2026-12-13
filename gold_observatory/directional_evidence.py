"""Fixed-window prospective evidence gates. Never promote on an early streak."""
import math
import random
from statistics import NormalDist

PROOF_RULES = {'days':30,'minimum_days':20,'minimum_targets':1000,'minimum_selected':100,
    'minimum_targets_per_day':20,'minimum_selected_per_day':3,
    'minimum_selected_days':8,'minimum_call_coverage':.05,'minimum_data_coverage':.25,
    'maximum_unknown_fraction':.05,'confidence_threshold':.6,'minimum_accuracy_lower':.55,
    'maximum_ece':.08,'family_alpha':.05,'bootstrap_repetitions':2000,'seed':23,'certificate_days':7,
    'algorithm_version':'fixed-window-flow-proof-v2',
    'paired_metrics':['loss_gain_control','loss_gain_frozen','loss_gain_frequency','hit_gain_control','hit_gain_frozen']}


def percentile(values,q):
    ordered=sorted(values);at=(len(ordered)-1)*q;lo=int(at);hi=min(lo+1,len(ordered)-1)
    return ordered[lo]+(ordered[hi]-ordered[lo])*(at-lo)


def evaluate(plan,daily,coverage,bins,now):
    rules=plan['rules']
    if rules!=PROOF_RULES:raise ValueError('Unrecognized directional proof rules')
    if not plan['created_us']<plan['start_us']<plan['end_us'] or plan['end_us']-plan['start_us']!=30*86_400_000_000:
        raise ValueError('Invalid registered prospective window')
    counts=sum(d['n'] for d in daily);selected=sum(d['selected'] for d in daily)
    hits=sum(d['selected_hits'] for d in daily);days=sum(d['n']>=rules['minimum_targets_per_day'] for d in daily)
    selected_days=sum(d['selected']>=rules['minimum_selected_per_day'] for d in daily)
    status={'status':'collecting','supported':False,'model_id':plan['model_id'],'plan_id':plan['plan_id'],
        'window_start_us':plan['start_us'],'window_end_us':plan['end_us'],'targets':counts,'selected_calls':selected,
        'days':days,'selected_days':selected_days,'confidence_threshold':rules['confidence_threshold'],
        'execution_eligible':False,'reasons':[],'basis':'Registered future next-candle targets, phase four only; not profit or future accuracy guaranteed.'}
    if now<plan['end_us']:
        status['reasons']=['registered_window_not_finished'];return status
    # A finished window is assessed as specified, including a failed/short window.
    status['status']='not_supported'
    reasons=status['reasons']
    possible=coverage.get('possible',0);eligible=coverage.get('eligible',0);unknown=coverage.get('unknown',0)
    if counts<rules['minimum_targets']:reasons.append('too_few_targets')
    if days<rules['minimum_days']:reasons.append('too_few_days')
    if selected<rules['minimum_selected'] or selected_days<rules['minimum_selected_days']:reasons.append('too_few_selected_calls')
    if not counts or selected/counts<rules['minimum_call_coverage']:reasons.append('insufficient_call_coverage')
    if not possible or eligible/possible<rules['minimum_data_coverage']:reasons.append('insufficient_data_coverage')
    if not eligible or unknown/eligible>rules['maximum_unknown_fraction']:reasons.append('too_many_unknown_targets')
    if not daily or not counts or not selected:return status
    metrics=rules['paired_metrics']
    # Share alpha across the hit floor, calibration check and paired comparisons.
    alpha=rules['family_alpha']/(len(metrics)+2)
    z=NormalDist().inv_cdf(1-alpha/2);rate=hits/selected
    lower=(rate+z*z/(2*selected)-z*math.sqrt(rate*(1-rate)/selected+z*z/(4*selected*selected)))/(1+z*z/selected)
    status.update(selected_accuracy=rate,selected_accuracy_lower=lower,
        control_selected_accuracy=(hits-sum(d['hit_gain_control'] for d in daily))/selected,
        frozen_selected_accuracy=(hits-sum(d['hit_gain_frozen'] for d in daily))/selected)
    if lower<=rules['minimum_accuracy_lower']:reasons.append('selected_accuracy_not_established')
    ece=sum(abs(b['probability_sum']-b['hits']) for b in bins)/selected
    status['selected_ece']=ece
    if ece>rules['maximum_ece']:reasons.append('selected_probabilities_not_calibrated')
    draws={k:[] for k in metrics};hit_rates=[];rng=random.Random(rules['seed'])
    for _ in range(rules['bootstrap_repetitions']):
        sample=[daily[rng.randrange(len(daily))] for _ in daily]
        n=sum(d['n'] for d in sample);calls=sum(d['selected'] for d in sample)
        hit_rates.append(sum(d['selected_hits'] for d in sample)/calls if calls else 0.)
        for k in metrics:
            divisor=calls if k.startswith('hit_') else n
            draws[k].append(sum(d[k] for d in sample)/divisor if divisor else 0.)
    intervals={k:[percentile(draws[k],alpha/2),percentile(draws[k],1-alpha/2)] for k in metrics}
    status['family_adjusted_day_block_intervals']=intervals
    block_lower=percentile(hit_rates,alpha/2)
    status['selected_accuracy_day_block_lower']=block_lower
    status['selected_accuracy_lower']=min(lower,block_lower)
    if block_lower<=rules['minimum_accuracy_lower']:reasons.append('selected_day_block_accuracy_not_established')
    for key,interval in intervals.items():
        if interval[0]<=0:reasons.append(key+'_not_established')
    if not reasons:
        status.update(status='supported_for_research_direction',supported=True,
            valid_until_us=plan['end_us']+rules['certificate_days']*86_400_000_000)
    if status['supported'] and now>=status['valid_until_us']:
        status.update(status='expired',supported=False);reasons.append('certificate_expired')
    return status
