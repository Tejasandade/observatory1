"""Describe the existing causal entry rules; never authorize an order."""
import math

from .autonomous import PARAMETERS, TERMINAL


def finite(value):
    return type(value) in (int,float) and math.isfinite(value)


def price(value):
    return f'{value:,.2f}' if finite(value) else 'unavailable'


def next_condition(source):
    p=source.get('plan') or {};long=source.get('side')=='long';frame=source.get('timeframe','selected')
    if source.get('watch_observation'):return source['watch_observation']['reason']
    if source.get('stage') in TERMINAL:return 'This watch ended. A new setup is required.'
    if source.get('paper'):return 'Track this recorded simulation. Its original entry is not a new entry opportunity.'
    if source.get('confirmed_us'):
        return f"A fresh post-confirmation {'ask' if long else 'bid'} must be inside {price(p.get('entry_low'))}–{price(p.get('entry_high'))}, with valid costs, reward/risk and account checks before the entry deadline."
    if source.get('phase')=='awaiting_retest':
        boundary=price(source.get('boundary'));direction='bullish' if long else 'bearish';side='above' if long else 'below'
        return f'A later {direction} {frame} candle must retest the frozen boundary {boundary} and close {side} it. A subsequent completed candle must then cross the retest extreme.'
    return f"Wait for a later {frame} candle to CLOSE {'at or above' if long else 'at or below'} {price(p.get('trigger'))}. A wick touching that price is insufficient."


def describe(source,policy,now,profile=None):
    profile=profile or {};g=source.get('geometry') or {};p=source.get('plan') or {}
    confirmed=finite(source.get('confirmed_us')) and 0<source['confirmed_us']<=now
    fresh=confirmed and all(finite(g.get(k)) and source['confirmed_us']<g[k]<=now and now-g[k]<=5e6 for k in ('quote_event_us','quote_received_us'))
    in_band=all(finite(v) for v in (g.get('entry'),p.get('entry_low'),p.get('entry_high'))) and p['entry_low']<=g['entry']<=p['entry_high']
    execution=policy.get('execution_costs') or {};rr=g.get('scenario_net_rr');minimum=profile.get('minimum_rr')
    has_rr=finite(rr) and finite(minimum)
    qualified=bool(policy.get('paper_entry_eligible') and policy.get('valid_until_us',0)>now)
    stage=source.get('stage');paper=bool(source.get('paper'))
    code='paper_active' if paper and stage=='paper_active' else 'paper_entry' if qualified else 'ended' if stage in TERMINAL else 'entry_checks' if confirmed else 'confirmation' if source.get('phase')=='awaiting_followthrough' else 'retest'
    account_reasons=[r for r in policy.get('account_reasons',[]) if r not in execution.get('reasons',[])]
    checks=[{'id':'confirmation','status':'passed' if confirmed else 'pending','label':'Completed-candle confirmation','detail':next_condition(source) if not confirmed else 'The later completed candle confirmed the frozen trigger.'},
            {'id':'quote','status':'passed' if fresh and in_band else 'pending','label':'Fresh quote / entry band','detail':'Quote is within five seconds and inside the frozen entry band; full spread/grid checks still apply.' if fresh and in_band else 'Assessed after confirmation; the fresh quote must be inside the frozen entry band.'},
            {'id':'costs','status':'passed' if execution.get('status')=='covered' else 'pending' if execution.get('status')=='pending' else 'blocked','label':'Contract & costs','detail':execution.get('reasons',['Costs not yet assessed.'])[0] if execution.get('reasons') else 'Current fee estimate is covered by the declared scenario.'},
            {'id':'reward','status':('passed' if rr>=minimum else 'blocked') if has_rr else 'pending','label':'Net reward / risk','detail':f'{rr:.2f}R assessed; minimum {minimum:.2f}R.' if has_rr else 'Assessed from the post-confirmation entry quote; no entry price is assumed yet.'},
            {'id':'account','status':'blocked' if account_reasons else 'passed','label':'Account / news overlay','detail':' · '.join(account_reasons) or 'No account/news blocking reason reported; no broker account synchronization.'}]
    observation=policy.get('watch_observation')
    if observation:
        code='objective_before_entry';qualified=False
        checks.insert(0,{'id':'objective','status':'blocked','label':'Objective observed before entry','detail':observation['reason']})
    return {'version':'entry-readiness-v2','step':code,'verdict':'WATCH ENDED' if observation else 'PAPER POSITION' if code=='paper_active' else 'PAPER ENTRY' if qualified else 'WAIT',
            'next_condition':observation['reason'] if observation else next_condition(source),'checks':checks,'confirmed':confirmed,'entry_qualified':qualified,
            'watch_observation':observation,
            'live_order_signal':False,'validation':'Profitability is unestablished for this strategy; qualification is for paper testing.',
            'entry':g.get('entry'),'entry_low':p.get('entry_low'),'entry_high':p.get('entry_high'),'stop':p.get('stop'),'target':p.get('target'),
            'net_rr':rr,'minimum_rr':minimum,'confirmed_us':source.get('confirmed_us'),'valid_until_us':policy.get('valid_until_us'),
            'entry_deadline_us':source.get('entry_deadline_us'),'remaining_confirmation_bars':max(0,PARAMETERS['watch_bars']-source.get('bars_waited',0))}
