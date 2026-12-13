"""Compact, escaped Telegram layouts with explicit paper/recovery semantics."""
import math
import os
from datetime import datetime,timedelta,timezone
from html import escape
from urllib.parse import urlencode

FORMAT_VERSION=2
IST=timezone(timedelta(hours=5,minutes=30))
TITLES={'candidate':'ENTRY CANDIDATE','paper_active':'PAPER ENTRY','target_reached':'TAKE PROFIT HIT',
        'stopped':'STOP LOSS HIT','time_exit':'TIME EXIT','suspended':'PAPER TRACKING PAUSED',
        'delayed_paper_status':'DELAYED PAPER STATUS'}
STATES={'paper_active':'Open paper position (at recorded time)','target_reached':'Target reached',
        'stopped':'Stop reached','time_exit':'Closed at time limit','suspended':'Tracking interrupted; path unknown'}


def number(value,*,ratio=False,signed=False):
    try:value=float(value)
    except (TypeError,ValueError):return None
    if not math.isfinite(value):return None
    digits=2 if ratio or abs(value)>=100 else 5 if abs(value)>=1 else 8
    result=format(value,('+' if signed else '')+f',.{digits}f')
    if not ratio and digits>2:result=result.rstrip('0').rstrip('.')
    return result


def price(value):
    # The supported paper markets quote gold/BTC; preserve two decimal places.
    try:value=float(value)
    except (TypeError,ValueError):return None
    if not math.isfinite(value):return None
    return format(value,',.2f') if abs(value)>=100 else number(value)


def stamp(value):
    try:return datetime.fromtimestamp(float(value)/1e6,IST).strftime('%d %b %Y, %I:%M:%S %p IST')
    except (TypeError,ValueError,OverflowError,OSError):return None


def chart_url(row):
    if not row.get('instrument'):return None
    query={'instrument':row['instrument']}
    if row.get('timeframe'):query['timeframe']=row['timeframe']
    section='autonomous-assistant' if row.get('kind') in ('signal','signal_watch') or row.get('source')=='independent' else 'entry-assistant' if row.get('kind')=='setup' else 'workspace'
    return os.getenv('GOLD_PUBLIC_ORIGIN','https://app.candlex.world').rstrip('/')+'/?'+urlencode(query)+'#'+section


def layout(row):
    plain=[];rich=[]
    def line(text='',bold=False,italic=False):
        text=str(text);plain.append(text);safe=escape(text)
        rich.append('<b>'+safe+'</b>' if bold else '<i>'+safe+'</i>' if italic else safe)
    def field(label,value):
        if value is None or value=='':return
        plain.append(label+': '+str(value));rich.append('<b>'+escape(label)+':</b> '+escape(str(value)))
    kind=row.get('kind');stage=row.get('stage','');paper=row.get('paper') or {};plan=row.get('plan') or {};g=row.get('geometry') or {}
    if kind=='signal_watch':
        title={'developing':'NEW WATCH','confirmation':'CONFIRMATION NEEDED','confirmed':'PRICE CONFIRMED · ENTRY CHECKS PENDING','ended':'WATCH ENDED'}.get(row.get('watch_phase'),'WATCH UPDATE')
        line('Candlex · '+title,bold=True);line('WATCH ONLY · NOT AN ENTRY',bold=True);line()
        line(' · '.join(str(v) for v in (row.get('instrument','').split(':')[-1],row.get('timeframe'),row.get('side','').upper()) if v),bold=True)
        line(row.get('condition','Wait for the required confirmation and entry checks.'))
        if row.get('watch_phase')=='ended' and row.get('reason'):line(row['reason'])
        field('Structural invalidation',price(plan.get('stop')));field('Conditional objective',price(plan.get('target')))
        field('Signal candle closed',stamp(row.get('origin_end_us')))
        field('Observed',stamp(row.get('updated_us')))
        field('Dispatch started',stamp(row.get('delivery_started_us')))
        if row.get('delivery_started_us') and row.get('updated_us'):
            field('Age at dispatch',str(max(0,round((row['delivery_started_us']-row['updated_us'])/1e6,1)))+' seconds')
        line();line('Do not place an order from this watch. A separate paper-entry alert requires all entry checks. Strategy profitability remains unestablished.',italic=True)
        return plain,rich,chart_url(row)
    if kind=='news':
        title={'upcoming':'NEWS IN 10 MINUTES OR LESS','scheduled_now':'NEWS · SCHEDULED NOW','date_window':'CALENDAR RISK WINDOW','published':'OFFICIAL RELEASE OBSERVED'}.get(row.get('news_phase'),'NEWS REMINDER')
        line('Candlex · '+title,bold=True);line();line(str(row.get('title','Scheduled macro event'))[:180],bold=True)
        field('Published' if row.get('news_phase')=='published' else 'Scheduled',stamp(row.get('scheduled_us')))
        if row.get('observed_us'):field('First observed' if row.get('news_phase')=='published' else 'Schedule checked',stamp(row['observed_us']))
        line();line('Date-only window; no exact announcement time is inferred.' if row.get('news_phase')=='date_window' else
                     'The scheduled time has arrived; actual figures are not confirmed by this reminder.' if row.get('news_phase')=='scheduled_now' else
                     'Observed official publication; no price direction or surprise is inferred.' if row.get('news_phase')=='published' else
                     'Review exposure and the scheduled release before a new entry.')
        line('Partial source coverage · Informational news alert · Not a trade signal.',italic=True)
        field('Account',row.get('owner_username','owner'))
        return plain,rich,row.get('source_url')
    if kind=='connection':
        line('Candlex · CONNECTION TEST',bold=True);line();field('Account',row.get('owner_username'));line('Private Telegram delivery is connected.');line();line('Test message · Not a trade signal.',italic=True)
        return plain,rich,None
    title=TITLES.get(stage,stage.replace('_',' ').upper()) if kind=='signal' else 'SETUP UPDATE' if kind=='setup' else 'PRICE ALERT'
    line('Candlex · '+title,bold=True)
    market=row.get('instrument','');venue,symbol=(market.split(':',1) if ':' in market else ('',market))
    scope=symbol+(' (Delta)' if venue=='delta' else ' (XM demo)' if venue=='mt5' else '')
    line(' · '.join(str(x) for x in (scope,row.get('timeframe'),row.get('side','').upper()) if x),bold=True)
    line()
    if kind=='signal':
        family={'break_retest':'Break and held retest','failed_break_reclaim':'Failed break and reclaim','directional_pullback':'Directional pullback'}.get(row.get('family'))
        if family:field('Setup',family);line()
        delayed=stage=='delayed_paper_status'
        if delayed:
            line('DELAYED DELIVERY — NOT A NEW ENTRY')
            field('Recorded status',STATES.get(row.get('original_stage'),str(row.get('original_stage','Recorded paper update')).replace('_',' ')));line()
        entry=paper.get('entry',g.get('entry',plan.get('entry')))
        field('Entry quote' if stage=='candidate' else 'Paper entry',price(entry))
        if stage=='candidate' and plan.get('entry_low') is not None and plan.get('entry_high') is not None:
            field('Allowed entry band',price(plan['entry_low'])+'–'+price(plan['entry_high']))
        field('Stop loss',price(plan.get('stop')));field('Take profit',price(plan.get('target')))
        rr=number(g.get('scenario_net_rr'),ratio=True)
        if rr:field('Net R:R (scenario)',rr+' : 1')
        brief=(row.get('signal_decision') or {}).get('brief') or {}
        review=brief.get('costs') or {}
        if review.get('fee_floor') is not None:
            line();field('Taker fees + GST (estimate)',price(review['fee_floor']))
            field('Declared cost budget',price(review.get('declared_cost')))
            threshold=review.get('required_win_rate')
            if threshold is not None:field('Break-even win rate',format(threshold*100,'.1f')+'% · threshold, not a forecast')
            field('Fee review','Covered by declared budget' if review.get('status')=='covered' else 'New entry blocked')
        for release in brief.get('recent_official_releases',[])[:1]:
            line();field('Recent official release',str(release.get('title',''))[:160])
        if brief.get('decision_key'):field('Entry review ID',brief['decision_key'][:12])
        policy=row.get('account_policy')
        if policy:
            line();field('Account profile',policy.get('profile_name'))
            field('Declared quantity',number(policy.get('scenario_quantity')))
            field('Stop-loss scenario',str(policy.get('currency',''))+' '+str(price(policy.get('scenario_loss')) or 'Unavailable'))
            line('Profile checks use declared account state; this is a reference paper setup.')
        if paper.get('exit') is not None:
            line();field('Paper exit',price(paper['exit']));net=number(paper.get('net_r'),ratio=True,signed=True)
            if net:field('Result (scenario)',net+' R')
        if stage=='suspended' or row.get('original_stage')=='suspended':
            line();line('Tracking paused. The intervening price path is unknown.')
        if stage=='candidate':
            field('Entry valid until',stamp(row.get('entry_deadline_us')))
            line();line('Candidate only; no paper entry filled yet.')
        line();field('Recorded' if delayed else 'Time',stamp(row.get('original_updated_us',row.get('updated_us'))))
    elif kind=='setup':
        field('Watch',str(row.get('label','Setup'))[:160]);field('Status',stage.replace('_',' ').capitalize())
        if row.get('reason'):line(' '.join(row['reason'].split())[:240])
        if plan:line();field('Entry quote',price(plan.get('entry',g.get('entry'))));field('Stop loss',price(plan.get('stop')));field('Take profit',price(plan.get('target')))
        decision=row.get('signal_decision')
        if decision:
            line();field('Current entry checks','Conditions fit the declared account scenario' if decision.get('watch_conditions_eligible') or decision.get('paper_entry_eligible') else 'Unconfirmed / blocked')
            for reason in decision.get('reasons',[])[:3]:line(reason)
            line('Watch update only. This does not admit an entry or reserve account risk.')
        line();field('Time',stamp(row.get('updated_us')))
    else:
        field('Watch',str(row.get('label','Price watch'))[:160])
        field('Trigger',str(row.get('basis','')).upper()+' crossed '+str(row.get('crossing',''))+' through '+(price(row.get('price')) or '—'))
        field('Observed quote',price(row.get('observed_price')));line();field('Time',stamp(row.get('quote_received_us')))
        field('Alert ID',row.get('id'))
    field('Account',row.get('owner_username','owner'));line()
    line('Paper simulation · No live order placed.' if kind=='signal' else 'Setup watch · No live order placed.' if kind=='setup' else 'Price watch · Not an entry signal.',italic=True)
    return plain,rich,chart_url(row)


def plain_message(row):
    lines,_,link=layout(row)
    return '\n'.join(lines)+('\n\nOpen chart:\n'+link if link else '')


def payload(row):
    _,lines,link=layout(row)
    body={'text':'\n'.join(lines),'parse_mode':'HTML','link_preview_options':{'is_disabled':True}}
    if link:body['reply_markup']={'inline_keyboard':[[{'text':'Official source ↗' if row.get('kind')=='news' else 'Open chart ↗','url':link}]]}
    return body
