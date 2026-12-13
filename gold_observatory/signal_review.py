"""Shared operational signal brief; no strategy override or broker adapter."""
from pathlib import Path

from .models import digest, now_us
from .signal_decisions import SignalDecisions
from .signal_execution import costs

VERSION = 'signal-review-v2'


class SignalReview(SignalDecisions):
    def __init__(self, policy, runtime, fee_schedule):
        super().__init__(policy, runtime)
        self.fee_schedule = fee_schedule
        from .watch_lifecycle import WatchLifecycle
        self.watch_lifecycle=WatchLifecycle(policy.workspace)
        for name in ('signal_review.py', 'signal_execution.py','event_awareness.py','entry_readiness.py','watch_lifecycle.py'):
            self.code_identity[name] = digest((Path(__file__).parent/name).read_text(encoding='utf-8'))
        if hasattr(runtime, 'performance'):
            runtime.performance['entry_gate'] = {'version':VERSION, 'code_identity':digest(self.code_identity)}
        policy.execution_provider = lambda source, now: costs(source,
            fee_schedule.snapshot(source.get('instrument'), now), runtime.products.get(source.get('instrument'), {}), now)

    def evaluate(self, owner, source, now=None, **options):
        now = now if now is not None else now_us()
        observation=self.watch_lifecycle.get(source,now)
        if observation:options['reserve']=False
        result = super().evaluate(owner, source, now, **options)
        execution = result.get('execution_costs') or {}
        result['decision_key'] = digest([result['decision_key'], execution.get('id')])
        if observation:
            result.update(state='watch_objective_observed',status='blocked',paper_entry_eligible=False,watch_conditions_eligible=False,
                          reasons=[observation['reason'],*result['reasons']],watch_observation=observation)
            result['decision_key']=digest([result['decision_key'],observation['id']])
        quote = source.get('geometry') or {}
        context = source.get('context_checks') or {}
        # These are the frozen setup observations; never relabel them as current.
        frames = [{k:f.get(k) for k in ('timeframe','state','event_us','status','ready')}
                  for f in context.get('frames', [])[:5]]
        news = self.policy.release_provider(now) if self.policy.release_provider else {}
        items = []
        for item in news.get('items', []):
            if len(items) >= 3: break
            if (item.get('category') in ('Monetary policy','Economic release')
                    and 0 <= now-item.get('published_us',0) <= 6*3600_000_000
                    and item['published_us'] <= item.get('observed_us',now+1) <= now):
                items.append({k:item.get(k) for k in ('id','title','url','published_us','observed_us')})
        from .entry_readiness import describe
        profile=(source.get('client_cost_profile') if source.get('origin')=='client_thesis' else self.runtime.autonomous.profile(source['instrument']))
        result['readiness']=describe(source,result,now,profile)
        from .signal_execution import opportunity
        result['readiness']['economics']=opportunity(source,self.fee_schedule.snapshot(source.get('instrument'),now),self.runtime.products.get(source.get('instrument'),{}),profile or {},now)
        result['brief'] = {
            'version':VERSION, 'decision_key':result['decision_key'],
            'source_id':result['source_id'], 'evidence_id':result.get('evidence_id'),
            'assessed_us':now, 'valid_until_us':result['valid_until_us'],
            'state':result['state'], 'paper_entry_eligible':result['paper_entry_eligible'],
            'reasons':result['reasons'][:8],
            'quote_event_id':quote.get('quote_event_id'),
            'quote_event_us':quote.get('quote_event_us'), 'quote_received_us':quote.get('quote_received_us'),
            'costs':execution, 'frames_at_setup':frames,
            'news_status':news.get('status','unavailable'), 'recent_official_releases':items,
            'account_revision':result['account_revision'],
            'pending_entry_reservations':result.get('pending_entry_reservations',0),
            'validation':'No reliable profitable strategy is established. Required win rate is a break-even threshold, not a prediction.',
            'forecast_role':'Forecast estimates do not authorize or override this entry decision.',
            'readiness':result['readiness'],
        }
        return result
