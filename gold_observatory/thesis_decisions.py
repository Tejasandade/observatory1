"""Adapt a client watch to shared eligibility checks without inventing a fill."""
from .entry_assistant import PARAMETERS
from .autonomous import product_tick


def key(identifier, version):
    return f'thesis:{identifier}:v{version}'


def source(thesis, state, product):
    plan=state.get('plan') or {};confirmation=state.get('confirmation') or {}
    reference=confirmation.get('reference_entry');atr=confirmation.get('atr')
    low=high=None
    if reference is not None and atr is not None:
        if thesis['side']=='long':low,high=thesis['upper'],reference+PARAMETERS['maximum_chase_atr']*atr
        else:low,high=reference-PARAMETERS['maximum_chase_atr']*atr,thesis['lower']
    return {'id':key(thesis['id'],thesis['version']),'origin':'client_thesis',
            'thesis_id':thesis['id'],'thesis_version':thesis['version'],
            'instrument':thesis['instrument'],'timeframe':thesis['timeframe'],'side':thesis['side'],
            'stage':'candidate' if state['stage']=='entry_candidate' else state['stage'],
            'created_us':thesis['created_us'],'updated_us':state.get('assessed_us'),
            'confirmed_us':confirmation.get('confirmed_us'),
            'entry_deadline_us':min(thesis['expires_us'],confirmation['expires_us']) if confirmation.get('expires_us') else thesis['expires_us'],
            'tick_size':product_tick(product),'evidence_id':confirmation.get('feature_id'),
            'plan':{'entry_low':low,'entry_high':high,'stop':thesis['invalidation'],'target':thesis['target']},
            'geometry':{'entry':plan.get('entry'),'risk':plan.get('risk_distance'),'reward':plan.get('reward_distance'),
                        'additional_cost':plan.get('cost_allowance'),'scenario_net_rr':plan.get('estimated_net_rr'),
                        'quote_event_id':plan.get('quote_event_id'),'quote_event_us':plan.get('quote_event_us'),
                        'quote_received_us':plan.get('quote_received_us')},
            'last_quote':{'bid':plan.get('bid'),'ask':plan.get('ask')},
            'client_cost_profile':{'allowance':thesis.get('cost_allowance'),'minimum_rr':thesis['minimum_rr'],
                                   'thesis_version':thesis['version']},
            'planned_hold_s':thesis['maximum_hold_minutes']*60 if thesis.get('maximum_hold_minutes') else None}
