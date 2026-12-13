"""One causal paper-entry decision for the chart and notification worker.

This is operational eligibility, never a statement of predictive edge or broker
permission. UI reads do not reserve risk or write to the audit log.
"""
import json
import math
from pathlib import Path

from .models import digest, now_us
from .autonomous import PARAMETERS, TERMINAL, MARKETS, HOLD_BARS, product_tick

VERSION = 'paper-decision-v3'
MAX_AGE_US = 5_000_000


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def entry_checks(source, now, *, runtime_reason=None, profile=None):
    """Recheck the exact assessed quote; never replace it with a newer price."""
    reasons = []
    if source.get('instrument') not in MARKETS or source.get('timeframe') not in HOLD_BARS:
        return ['This execution market or entry-engine timeframe is unsupported.']
    stage = source.get('stage')
    if runtime_reason:
        reasons.append(runtime_reason)
    if stage not in ('candidate', 'paper_active'):
        reasons.append('Setup is finished.' if stage in TERMINAL else 'Waiting for entry-engine qualification.')
        return reasons
    g, p = source.get('geometry') or {}, source.get('plan') or {}
    confirmed, deadline = source.get('confirmed_us'), source.get('entry_deadline_us')
    if not finite(confirmed) or not 0 < confirmed <= now:
        reasons.append('A completed confirmation is required.')
    if not finite(deadline) or deadline <= now:
        reasons.append('The entry window is missing or expired.')
    for field in ('quote_event_us', 'quote_received_us'):
        value = g.get(field)
        if not finite(value) or not 0 <= now - value <= MAX_AGE_US:
            reasons.append('Assessed quote market time and receipt must both be within 5 seconds.')
            break
    if finite(confirmed) and any(not finite(g.get(k)) or g[k] <= confirmed for k in ('quote_event_us', 'quote_received_us')):
        reasons.append('The assessed quote must follow confirmation.')
    if not g.get('quote_event_id'):
        reasons.append('Assessed quote evidence is missing.')
    if not source.get('last_evidence_id',source.get('evidence_id')):
        reasons.append('Completed confirmation evidence is missing.')
    entry, stop, target = g.get('entry'), p.get('stop'), p.get('target')
    side = source.get('side')
    valid = all(finite(v) and v > 0 for v in (entry, stop, target)) and side in ('long', 'short')
    if not valid or not (stop < entry < target if side == 'long' else target < entry < stop):
        reasons.append('Entry, stop and target geometry is invalid.')
    low, high = p.get('entry_low'), p.get('entry_high')
    if not all(finite(v) for v in (low, high, entry)) or not low <= entry <= high:
        reasons.append('The assessed entry is outside the frozen entry band.')
    cost, rr = g.get('additional_cost'), g.get('scenario_net_rr')
    if not finite(cost) or cost < 0 or not finite(rr) or rr <= 0:
        reasons.append('A valid explicit cost and net reward-to-risk scenario is required.')
    if valid and finite(cost) and cost >= 0:
        risk, reward = abs(entry - stop), abs(target - entry)
        expected = (reward - cost) / (risk + cost)
        if not finite(rr) or abs(rr - expected) > 1e-6:
            reasons.append('Recorded net reward-to-risk does not match entry geometry and costs.')
        tick = source.get('tick_size')
        if not finite(tick) or tick <= 0 or risk < tick * PARAMETERS['minimum_risk_ticks']:
            reasons.append('Verified tick size and minimum structural risk are required.')
        elif any(abs(price / tick - round(price / tick)) > 1e-6 for price in (entry,stop,target)):
            reasons.append('Entry, stop or target is off the product price grid.')
        q = (source.get('paper') or {}).get('entry_quote') or source.get('last_quote') or {}
        bid, ask = q.get('bid'), q.get('ask')
        if not all(finite(v) and v > 0 for v in (bid, ask)) or ask < bid:
            reasons.append('The assessed two-sided quote is missing or invalid.')
        elif (abs(entry - (ask if side == 'long' else bid)) > 1e-7 or
              ask - bid > PARAMETERS['max_spread_risk'] * risk):
            reasons.append('Entry-side quote or spread-to-risk check failed.')
    if profile is not None:
        minimum = profile.get('minimum_rr')
        if profile.get('allowance') is None or not finite(rr) or not finite(minimum) or rr < minimum:
            reasons.append('Current entry-engine cost or minimum reward-to-risk checks do not pass.')
        elif cost != profile['allowance']:
            reasons.append('Cost settings changed since this quote was assessed.')
    return list(dict.fromkeys(reasons))


class SignalDecisions:
    def __init__(self, policy, runtime):
        self.policy, self.runtime = policy, runtime
        from .news_reaction import observation
        from .market_news import view as release_view
        policy.reaction_provider=lambda instrument,now:observation(getattr(runtime,'engine',None),instrument,now)
        policy.release_provider=lambda now:release_view(now=now)
        self.code_identity={name:digest((Path(__file__).parent/name).read_text(encoding='utf-8'))
                            for name in ('signal_decisions.py','signal_policy.py','thesis_decisions.py','entry_assistant.py','news_reaction.py','market_news.py','economic_calendar.py','signal_intelligence.py')}
        if hasattr(runtime,'performance'):
            runtime.performance['entry_gate']={'version':VERSION,'code_identity':digest(self.code_identity)}
        with policy.workspace.lock, policy.workspace.db:
            policy.workspace.db.executescript('''CREATE TABLE IF NOT EXISTS signal_decision_audit(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL,
                decision_key TEXT NOT NULL, phase TEXT NOT NULL, assessed_us INTEGER NOT NULL,
                body TEXT NOT NULL, UNIQUE(owner,decision_key,phase));
                CREATE INDEX IF NOT EXISTS signal_decision_owner ON signal_decision_audit(owner,seq);''')

    def evaluate(self, owner, source, now=None, *, reserve=False, require_current=False):
        now = now if now is not None else now_us()
        rt = self.runtime
        reason = 'Offline archive: fresh paper admission is paused.' if rt.offline else rt.fatal or rt.broker_blocks().get(source.get('instrument'))
        client=source.get('origin')=='client_thesis'
        profile = source.get('client_cost_profile') if client else rt.autonomous.profile(source['instrument'])
        checks = entry_checks(source, now, runtime_reason=reason, profile=profile)
        product=rt.products.get(source['instrument'],{})
        if product_tick(product)!=source.get('tick_size') or product_tick(product) is None:
            checks.append('Verified current product specification is unavailable or changed.')
        if finite(product.get('available_us')) and product['available_us']>now:
            checks.append('Product specification is not yet available at this assessment time.')
        if require_current:
            if client:
                t=rt.entry.items.get(source.get('thesis_id'))
                if not t or t['version']!=source.get('thesis_version'):
                    checks.append('Client watch was edited or archived after this update was recorded.')
                else:
                    current=self.thesis_source(t['id'])
                    if current['stage']!=source.get('stage'):checks.append('Client watch state changed after this update was recorded.')
                    checks.extend('Current watch: '+r for r in entry_checks(current,now,profile=current['client_cost_profile']))
            else:
                identifier=source.get('source_id',source.get('id'))
                current=rt.autonomous.items.get(identifier)
                if not current or current.get('stage')!=source.get('stage'):
                    checks.append('Setup is no longer in the recorded eligible state; review its current chart status.')
                elif any(current.get(k)!=source.get(k) for k in ('instrument','timeframe','side','plan')):
                    checks.append('Setup identity or frozen levels changed after this update was recorded.')
                else:checks.extend('Current setup: '+r for r in entry_checks(current,now,profile=profile))
        # Serialize account revision, assessment and admission on the same lock.
        with self.policy.workspace.lock:
            revision = self.policy.read(owner)['revision']
            account = (self.policy.admit if reserve and not checks and not client else self.policy.evaluate)(owner, source, now)
        reasons = list(dict.fromkeys(checks + account['reasons']))
        eligible = not reasons
        paper = bool(source.get('paper'))
        state = ('reference_paper_tracking' if paper and source.get('stage') == 'paper_active' else
                 'finished' if source.get('stage') in TERMINAL else
                 ('watch_conditions_qualified' if client else 'paper_entry_eligible') if eligible else 'entry_blocked' if source.get('confirmed_us') else 'waiting_confirmation')
        deadlines = [now + MAX_AGE_US]
        if finite(account.get('valid_until_us')):deadlines.append(account['valid_until_us'])
        deadlines += [int(source['geometry'][k]) + MAX_AGE_US for k in ('quote_event_us','quote_received_us') if finite((source.get('geometry') or {}).get(k))]
        deadlines.append(int(source['entry_deadline_us']) if finite(source.get('entry_deadline_us')) else now)
        result = {**account, 'version':VERSION, 'assessed_us':now,
                  'valid_until_us':min(deadlines),
                  'source_id':source.get('source_id', source.get('id')), 'state':state,
                  'instrument':source.get('instrument'),'timeframe':source.get('timeframe'),'side':source.get('side'),
                  'account_status':account['status'], 'account_reasons':account['reasons'],
                  'status':account['status'] if eligible else 'blocked', 'reasons':reasons,
                  'paper_entry_eligible':eligible and not client, 'watch_conditions_eligible':eligible and client,
                  'origin':'client_thesis' if client else 'independent', 'execution_eligible':False,
                  'account_revision':revision, 'strategy_validation':'unestablished',
                  'gate_code_identity':self.code_identity,
                  'forecast_role':'advisory_only', 'reference_paper':paper}
        identity = {k:result[k] for k in ('version','source_id','state','status','reasons','account_revision')}
        identity['gate_code_identity']=self.code_identity
        identity.update(plan=source.get('plan'),quote_id=(source.get('geometry') or {}).get('quote_event_id'),
                        evidence_id=source.get('last_evidence_id',source.get('evidence_id')),cost_profile=profile)
        result['decision_key'] = digest(identity)
        result['evidence_id'] = identity['evidence_id']
        return result

    def thesis_source(self, identifier):
        from .thesis_decisions import source
        t=self.runtime.entry.items.get(identifier);s=self.runtime.entry.states.get(identifier)
        return source(t,s,self.runtime.products.get(t['instrument'])) if t and s else None

    def watch_source(self, kind, identifier, original):
        if kind=='thesis':return self.thesis_source(identifier)
        fields=('id','instrument','timeframe','side','stage','confirmed_us','entry_deadline_us',
                'tick_size','plan','geometry','last_quote','last_evidence_id','evidence_id')
        result={k:original[k] for k in fields if k in original}
        if original.get('paper'):result['paper']={k:original['paper'][k] for k in ('entry','entry_us','entry_quote') if k in original['paper']}
        return result

    def watch(self, owner, notification, now=None, *, record=False):
        source=notification.get('entry_assessment')
        if not source:return {'status':'unavailable','paper_entry_eligible':False,'watch_conditions_eligible':False,
                              'execution_eligible':False,'notification_role':'watch_only',
                              'reasons':['This older watch update has no complete entry assessment.']}
        result={**self.evaluate(owner,source,now,require_current=True),'notification_role':'watch_only'}
        # Watches do not constitute paper admission and never reserve capital.
        return self.record(owner,result,'watch_delivery') if record else result

    def record(self, owner, result, phase):
        # Bounded transition log. No UI-poll writes, no tokens or chat IDs.
        with self.policy.workspace.lock, self.policy.workspace.db:
            db = self.policy.workspace.db
            db.execute('INSERT OR IGNORE INTO signal_decision_audit(owner,decision_key,phase,assessed_us,body) VALUES(?,?,?,?,?)',
                       (owner,result['decision_key'],phase,result['assessed_us'],json.dumps(result,allow_nan=False)))
            db.execute('DELETE FROM signal_decision_audit WHERE owner=? AND seq NOT IN (SELECT seq FROM signal_decision_audit WHERE owner=? ORDER BY seq DESC LIMIT 1000)',(owner,owner))
            db.execute('DELETE FROM signal_decision_audit WHERE seq NOT IN (SELECT seq FROM signal_decision_audit ORDER BY seq DESC LIMIT 10000)')
        return result

    def admit(self, owner, source, now=None):
        return self.record(owner, self.evaluate(owner,source,now,reserve=True,require_current=True), 'notification_admission')

    def delivery(self, owner, source, now=None):
        # A new account declaration clears old pending reservations. Re-admit
        # atomically before delivery, otherwise several queued signals could
        # all consume the same freshly reset allowance.
        return self.record(owner, self.evaluate(owner,source,now,reserve=True,require_current=True), 'notification_delivery')

    def history(self, owner, limit=30):
        with self.policy.workspace.lock:
            rows = self.policy.workspace.db.execute('SELECT body,phase FROM signal_decision_audit WHERE owner=? ORDER BY seq DESC LIMIT ?', (owner,min(100,max(1,limit)))).fetchall()
        return [{**json.loads(body),'phase':phase} for body,phase in rows]
