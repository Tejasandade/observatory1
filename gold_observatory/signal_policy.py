"""Per-account signal admission. Declared limits, never broker execution authority."""
import json
import math
from datetime import datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from .models import StrictModel, digest, now_us


class Contract(StrictModel):
    instrument: str
    cash_per_price_unit: float = Field(gt=0, le=1e9)
    quantity_step: float = Field(gt=0, le=1e9)
    minimum_quantity: float = Field(gt=0, le=1e9)
    maximum_quantity: float = Field(gt=0, le=1e9)
    cost_per_quantity: float = Field(ge=0, le=1e9)

    @model_validator(mode='after')
    def valid(self):
        from .autonomous import MARKETS
        if self.instrument not in MARKETS or self.minimum_quantity > self.maximum_quantity:
            raise ValueError('Choose a supported execution market and valid quantity bounds')
        return self


class FirmProfile(StrictModel):
    id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    name: str = Field(min_length=1, max_length=80)
    firm: str = Field(default='Custom', max_length=80)
    phase: str = Field(default='Evaluation', max_length=80)
    currency: str = Field(default='USD', pattern=r'^[A-Z]{3}$')
    rules_url: str = Field(default='', max_length=500)
    rules_confirmed: bool = False
    initial_balance: float = Field(gt=0, le=1e10)
    daily_loss_percent: float = Field(gt=0, le=100)
    daily_basis: Literal['day_start_balance','day_start_equity'] = 'day_start_balance'
    total_loss_percent: float = Field(gt=0, le=100)
    drawdown_basis: Literal['static','eod_balance','intraday_equity'] = 'static'
    reset_timezone: str = Field(default='Europe/Prague', max_length=80)
    reset_hour: int = Field(default=0, ge=0, le=23)
    risk_percent: float = Field(default=.25, gt=0, le=5)
    reserve_percent: float = Field(default=.5, ge=0, le=10)
    max_open_risk_percent: float = Field(default=1.0, gt=0, le=20)
    max_correlated_risk_percent: float = Field(default=.5, gt=0, le=20)
    minimum_rr: float = Field(default=1.5, ge=.5, le=20)
    max_trades_day: int = Field(default=3, ge=1, le=100)
    max_positions: int = Field(default=2, ge=1, le=100)
    snapshot_max_age_s: int = Field(default=300, ge=30, le=900)
    weekdays: list[int] = Field(default_factory=lambda: [0,1,2,3,4], min_length=1, max_length=7)
    session_start_minute: int = Field(default=0, ge=0, le=1439)
    session_end_minute: int = Field(default=1440, ge=1, le=1440)
    allow_overnight: bool = False
    allow_weekend: bool = False
    flat_minute: int = Field(default=1260, ge=0, le=1439)
    news_restricted: bool = True
    news_before_minutes: int = Field(default=5, ge=0, le=240)
    news_after_minutes: int = Field(default=5, ge=0, le=240)
    profit_target_percent: float | None = Field(default=None, gt=0, le=100)
    minimum_trading_days: int = Field(default=0, ge=0, le=365)
    contracts: list[Contract] = Field(default_factory=list, max_length=10)

    @model_validator(mode='after')
    def valid(self):
        try: ZoneInfo(self.reset_timezone)
        except Exception: raise ValueError('Timezone is unavailable; install tzdata or select a supported IANA timezone')
        if self.rules_confirmed and not self.rules_url.strip():
            raise ValueError('Record the current firm/account rules reference before confirming the profile')
        if any(x not in range(7) for x in self.weekdays) or self.session_start_minute >= self.session_end_minute:
            raise ValueError('Use valid weekdays and a same-day session start before end')
        if len({x.instrument for x in self.contracts}) != len(self.contracts):
            raise ValueError('Duplicate execution-market specification')
        return self


class AccountState(StrictModel):
    balance: float = Field(gt=0, le=1e10)
    equity: float = Field(gt=0, le=1e10)
    day_start_balance: float = Field(gt=0, le=1e10)
    day_start_equity: float = Field(gt=0, le=1e10)
    peak_eod_balance: float = Field(gt=0, le=1e10)
    peak_equity: float = Field(gt=0, le=1e10)
    open_risk: float = Field(ge=0, le=1e10)
    correlated_open_risk: float = Field(ge=0, le=1e10)
    trades_today: int = Field(ge=0, le=10000)
    open_positions: int = Field(ge=0, le=10000)
    trading_days: int = Field(default=0, ge=0, le=10000)

    @model_validator(mode='after')
    def valid(self):
        if self.peak_equity < self.equity or self.correlated_open_risk > self.open_risk:
            raise ValueError('Peak equity or correlated open-risk totals are inconsistent')
        return self


class NewsEvent(StrictModel):
    title: str = Field(min_length=1, max_length=160)
    at_us: int = Field(gt=0)
    end_us: int | None = Field(default=None,gt=0)
    source: str = Field(min_length=1, max_length=500)
    instruments: list[str] = Field(default_factory=list, max_length=10)  # empty = all

    @model_validator(mode='after')
    def valid(self):
        from .autonomous import MARKETS
        if any(x not in MARKETS for x in self.instruments):
            raise ValueError('News restrictions must name supported execution markets, or leave the list empty for all')
        if self.end_us is not None and self.end_us<self.at_us:raise ValueError('News window ends before it starts')
        return self


class PolicySettings(StrictModel):
    mode: Literal['normal','prop'] = 'normal'
    active_profile: str | None = None
    profiles: list[FirmProfile] = Field(default_factory=list, max_length=20)
    news_guard: bool = False
    automatic_calendar: bool = True
    post_news_checks: bool = True
    official_release_guard: bool = True
    calendar: list[NewsEvent] = Field(default_factory=list, max_length=200)
    calendar_verified_until_us: int = Field(default=0, ge=0)

    @model_validator(mode='after')
    def valid(self):
        ids=[x.id for x in self.profiles]
        if len(ids)!=len(set(ids)): raise ValueError('Duplicate profile ID')
        if self.mode=='prop' and self.active_profile not in ids:
            raise ValueError('Select an existing prop profile before enabling prop mode')
        return self


def trading_day(profile, now):
    local=datetime.fromtimestamp(now/1e6,ZoneInfo(profile['reset_timezone']))
    return (local-timedelta(hours=profile['reset_hour'])).date().isoformat()


def assess(settings, accounts, candidate, now):
    """Pure account overlay; no signal-strength score or permission to send orders."""
    result={'status':'normal','mode':settings.get('mode','normal'),'reasons':[],
            'execution_eligible':False,'basis':'Declared account scenario; no broker synchronization or fill guarantee.'}
    reasons=result['reasons']; profile=None; end=now; deadlines=[now+5_000_000]
    if candidate:
        from .autonomous import HOLD_BARS, frame_seconds
        hold=candidate.get('planned_hold_s') if candidate.get('origin')=='client_thesis' else None
        end=now+(hold or HOLD_BARS.get(candidate.get('timeframe'),12)*frame_seconds(candidate['timeframe']))*1_000_000
    if result['mode']=='prop':
        profile=next((p for p in settings.get('profiles',[]) if p['id']==settings.get('active_profile')),None)
        if not profile: reasons.append('Selected prop profile is unavailable')
    if profile:
        result.update(profile_id=profile['id'],profile_name=profile['name'],currency=profile['currency'])
        if not profile['rules_confirmed']: reasons.append('Confirm the firm, phase and current rules before using this profile')
        state=accounts.get(profile['id'])
        if not state or state.get('profile_hash')!=digest(profile):
            reasons.append('Update account state for these exact profile rules');state=None
        if state:
            deadlines.append(state['observed_us']+int(profile['snapshot_max_age_s']*1e6))
            if not 0<=now-state['observed_us']<=profile['snapshot_max_age_s']*1e6:
                reasons.append('Account state is stale; update equity, costs, positions and remaining risk')
            if state['trading_day']!=trading_day(profile,now): reasons.append('Daily reset passed; provide the new reset balances')
            if state['trades_today']>=profile['max_trades_day']: reasons.append('Daily trade limit reached')
            if state['open_positions']>=profile['max_positions']: reasons.append('Open-position limit reached')
            capital=profile['initial_balance']; reserve=capital*profile['reserve_percent']/100
            daily_floor=state[profile['daily_basis']]-capital*profile['daily_loss_percent']/100
            anchor=capital if profile['drawdown_basis']=='static' else max(capital,state['peak_eod_balance' if profile['drawdown_basis']=='eod_balance' else 'peak_equity'])
            total_floor=anchor-capital*profile['total_loss_percent']/100
            headrooms={'per_trade':capital*profile['risk_percent']/100,
                'daily_loss':state['equity']-daily_floor-reserve-state['open_risk'],
                'total_drawdown':state['equity']-total_floor-reserve-state['open_risk'],
                'open_risk':capital*profile['max_open_risk_percent']/100-state['open_risk'],
                'correlated_risk':capital*profile['max_correlated_risk_percent']/100-state['correlated_open_risk']}
            budget=max(0,min(headrooms.values())); result.update(risk_budget=round(budget,2),daily_floor=daily_floor,total_floor=total_floor,limiting_constraint=min(headrooms,key=headrooms.get))
            if budget<=0: reasons.append('Remaining loss or exposure allowance is exhausted after the safety reserve')
            target=profile.get('profit_target_percent')
            result['minimum_days_remaining']=max(0,profile['minimum_trading_days']-state['trading_days'])
            if target: result['profit_target_remaining']=max(0,round(capital*(1+target/100)-state['balance'],2))
            if target and state['balance']>=capital*(1+target/100) and state['open_positions']==0:
                result['target_progress']='Target balance reached; firm must verify all objectives'
        local=datetime.fromtimestamp(now/1e6,ZoneInfo(profile['reset_timezone']));minute=local.hour*60+local.minute
        close=local.replace(hour=profile['session_end_minute']//60,minute=profile['session_end_minute']%60,second=0,microsecond=0) if profile['session_end_minute']<1440 else (local+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0)
        deadlines.append(int(close.timestamp()*1e6))
        reset=local.replace(hour=profile['reset_hour'],minute=0,second=0,microsecond=0)
        if reset<=local:reset+=timedelta(days=1)
        deadlines.append(int(reset.timestamp()*1e6))
        if local.weekday() not in profile['weekdays'] or not profile['session_start_minute']<=minute<profile['session_end_minute']:
            reasons.append('Outside the profile trading session')
        if candidate:
            from .autonomous import HOLD_BARS, frame_seconds
            finish=datetime.fromtimestamp(end/1e6,ZoneInfo(profile['reset_timezone']))
            if not profile['allow_overnight']:
                flat=local.replace(hour=profile['flat_minute']//60,minute=profile['flat_minute']%60,second=0,microsecond=0)
                deadlines.append(int(flat.timestamp()*1e6)-(end-now))
                if end>=int(flat.timestamp()*1e6): reasons.append('Planned holding deadline crosses the daily flat time')
            if not profile['allow_weekend']:
                # Reject any potential hold crossing Saturday, including a Friday entry.
                days=(5-local.weekday())%7
                weekend=(local+timedelta(days=days)).replace(hour=0,minute=0,second=0,microsecond=0)
                deadlines.append(int(weekend.timestamp()*1e6)-(end-now))
                if local.weekday()>=5 or end>=int(weekend.timestamp()*1e6): reasons.append('Planned holding deadline crosses the weekend restriction')
            spec=next((c for c in profile['contracts'] if c['instrument']==candidate['instrument']),None)
            if spec is None: reasons.append('No verified account contract specification for this execution market')
            else:
                g=candidate.get('geometry') or {};plan=candidate.get('plan') or {};entry=g.get('entry')
                if not entry or not plan.get('stop') or not plan.get('target') or candidate.get('side') not in ('long','short'):
                    reasons.append('Entry, stop and target are not ready')
                else:
                    stop,target=plan['stop'],plan['target'];long=candidate['side']=='long'
                    if not (stop<entry<target if long else target<entry<stop): reasons.append('Entry/stop/target geometry is invalid')
                    if not 0<=now-g.get('quote_received_us',0)<=5e6: reasons.append('A fresh same-market assessed quote is required')
                    cost=max(spec['cost_per_quantity'],(g.get('additional_cost') or 0)*spec['cash_per_price_unit'])
                    loss=abs(entry-stop)*spec['cash_per_price_unit']+cost
                    reward=abs(target-entry)*spec['cash_per_price_unit']-cost
                    if loss<=0 or reward<=0 or reward/loss<profile['minimum_rr']: reasons.append('Net reward-to-risk is below the profile minimum')
                    if state and loss>0:
                        step=spec['quantity_step'];quantity=math.floor(min(result['risk_budget']/loss,spec['maximum_quantity'])/step+1e-10)*step
                        if quantity<spec['minimum_quantity'] or quantity*loss>result['risk_budget']+1e-7: reasons.append('Remaining allowance cannot fit the minimum trade quantity')
                        else: result.update(scenario_quantity=round(quantity,10),scenario_loss=round(quantity*loss,2))
    news_required=settings.get('news_guard') or profile and profile['news_restricted']
    if candidate and candidate.get('origin')=='client_thesis' and not candidate.get('planned_hold_s') and (news_required or profile and (not profile['allow_overnight'] or not profile['allow_weekend'])):
        reasons.append('Set a maximum holding duration for this client watch before account/news holding restrictions can be assessed')
    before=profile['news_before_minutes'] if profile else 5;after=profile['news_after_minutes'] if profile else 5
    events=[]
    if news_required:
        deadlines.extend([settings.get('_calendar_reviewed_us',0)+86400_000_000,
                          settings.get('calendar_verified_until_us',0)-(end-now)-before*60_000_000])
        if not 0<=now-settings.get('_calendar_reviewed_us',0)<=86400e6:
            reasons.append('News calendar review is older than 24 hours; review restricted releases again')
        if settings.get('calendar_verified_until_us',0)<end+before*60e6:
            reasons.append('Reviewed news calendar does not cover the planned holding window')
        automatic=settings.get('_automatic_calendar',{}) if settings.get('automatic_calendar',True) else {}
        if automatic and not automatic.get('healthy'):
            reasons.append('Automatic calendar has unavailable or stale sources; verify complete event coverage')
        events=settings.get('calendar',[])+automatic.get('events',[])
    if settings.get('official_release_guard',True):
        events+=settings.get('_official_release_events',[])
        if settings.get('_release_news') is not None:
            result['release_news']=settings['_release_news']
            if settings['_release_news'].get('status') in ('unavailable','stale'):
                reasons.append('Official release feeds are unavailable or stale; enabled release protection cannot qualify a new entry.')
    for event in events:
        if candidate and event['instruments'] and candidate['instrument'] not in event['instruments']: continue
        admission_boundary=event['at_us']-before*60_000_000-(end-now)
        if admission_boundary>now:deadlines.append(admission_boundary)
        if now<=(event.get('end_us') or event['at_us'])+after*60e6 and end>=event['at_us']-before*60e6:
            reasons.append('Restricted news window: '+event['title'])
    if candidate and settings.get('post_news_checks',True):
        from .news_reaction import recent_window,assess as reaction_assess
        window=recent_window(events,candidate['instrument'],after,now)
        if window:
            reaction=reaction_assess(window,candidate,now,settings.get('_post_news_context'))
            result['post_news']=reaction
            reasons.extend(reaction['reasons']);deadlines.append(reaction['valid_until_us'])
    result['status']='blocked' if reasons else 'within_declared_limits' if profile else 'normal'
    result['valid_until_us']=min(deadlines)
    return result


class SignalPolicyStore:
    """Bounded one-row-per-user settings, on the existing small workspace WAL."""
    def __init__(self, workspace):
        self.workspace=workspace
        self.calendar_provider=None
        self.reaction_provider=None
        self.release_provider=None
        self.execution_provider=None
        with workspace.lock,workspace.db:
            workspace.db.execute('CREATE TABLE IF NOT EXISTS signal_policies(owner TEXT PRIMARY KEY,revision INTEGER NOT NULL,body TEXT NOT NULL)')
            workspace.db.execute('CREATE TABLE IF NOT EXISTS signal_reservations(owner TEXT NOT NULL,profile TEXT NOT NULL,source TEXT NOT NULL,risk REAL NOT NULL,PRIMARY KEY(owner,profile,source))')

    def read(self, owner):
        with self.workspace.lock:
            row=self.workspace.db.execute('SELECT revision,body FROM signal_policies WHERE owner=?',(owner,)).fetchone()
        return {'revision':row[0],**json.loads(row[1])} if row else {'revision':0,'settings':PolicySettings().model_dump(),'accounts':{}}

    def write(self,owner,revision,settings=None,account=None,now=None,*,account_observed_us=None,account_source=None,account_ref_hash=None):
        from .workspace_store import WorkspaceError
        now=now or now_us()
        with self.workspace.lock,self.workspace.db:
            data=self.read(owner)
            if data['revision']!=revision: raise WorkspaceError(409,'Signal settings changed in another tab; reload first')
            if settings is not None:
                previous=data['settings'];data['settings']=PolicySettings.model_validate(settings).model_dump()
                if any(previous.get(k)!=data['settings'].get(k) for k in ('calendar','calendar_verified_until_us')):
                    data['calendar_reviewed_us']=now
                ids={p['id'] for p in data['settings']['profiles']}
                data['accounts']={k:v for k,v in data['accounts'].items() if k in ids}
                for row in self.workspace.db.execute('SELECT DISTINCT profile FROM signal_reservations WHERE owner=?',(owner,)).fetchall():
                    if row[0] not in ids:self.workspace.db.execute('DELETE FROM signal_reservations WHERE owner=? AND profile=?',(owner,row[0]))
            if account:
                ident,value=account
                profile=next((p for p in data['settings']['profiles'] if p['id']==ident),None)
                if not profile: raise WorkspaceError(404,'Profile not found')
                state=AccountState.model_validate(value).model_dump()
                previous=data['accounts'].get(ident)
                if previous and account_ref_hash and previous.get('account_ref_hash') not in (None,account_ref_hash):
                    raise WorkspaceError(422,'This profile is bound to a different account; create a separate account profile')
                if previous and previous.get('profile_hash')==digest(profile):
                    if state['peak_equity']<previous['peak_equity'] or state['peak_eod_balance']<previous['peak_eod_balance']:
                        raise WorkspaceError(422,'Recorded account high-water marks cannot decrease')
                    if previous['trading_day']==trading_day(profile,now) and state['trades_today']<previous['trades_today']:
                        raise WorkspaceError(422,'Entries counted in the current reset day cannot decrease')
                observed=now if account_observed_us is None else account_observed_us
                if not 0<=now-observed<=profile['snapshot_max_age_s']*1e6:raise WorkspaceError(422,'Imported account observation is stale or in the future')
                data['accounts'][ident]={**state,'observed_us':observed,'trading_day':trading_day(profile,observed),'profile_hash':digest(profile),
                                        'source':account_source or 'manual_declaration',
                                        'account_ref_hash':account_ref_hash or (previous or {}).get('account_ref_hash')}
                self.workspace.db.execute('DELETE FROM signal_reservations WHERE owner=? AND profile=?',(owner,ident))
            data['revision']+=1
            body={k:v for k,v in data.items() if k!='revision'}
            self.workspace.db.execute('INSERT OR REPLACE INTO signal_policies VALUES(?,?,?)',(owner,data['revision'],json.dumps(body,allow_nan=False)))
            return data

    def evaluate(self,owner,candidate=None,now=None):
        with self.workspace.lock:
            data=self.read(owner);profile=data['settings'].get('active_profile')
            source=(candidate or {}).get('source_id',(candidate or {}).get('id',''))
            rows=self.workspace.db.execute('SELECT risk FROM signal_reservations WHERE owner=? AND profile=? AND source<>?',(owner,profile,source)).fetchall()
            account=data['accounts'].get(profile)
            if account and rows:
                risk=sum(r[0] for r in rows)
                for key in ('open_risk','correlated_open_risk'):account[key]+=risk
                for key in ('open_positions','trades_today'):account[key]+=len(rows)
            automatic=self.calendar_provider() if self.calendar_provider and data['settings'].get('automatic_calendar',True) else {}
            stamp=now if now is not None else now_us()
            profile_data=next((p for p in data['settings'].get('profiles',[]) if p['id']==profile),None) if data['settings'].get('mode')=='prop' else None
            required=data['settings'].get('news_guard') or profile_data and profile_data['news_restricted']
            releases=[];release_news=None
            if data['settings'].get('official_release_guard',True) and self.release_provider:
                news=self.release_provider(stamp)
                for item in news.get('items',[]):
                    published=item.get('published_us',0);observed=item.get('observed_us',stamp+1)
                    if (item.get('category') in ('Monetary policy','Economic release') and
                        0<=stamp-published<=6*3600_000_000 and published<=observed<=stamp):
                        releases.append({'title':'Published release: '+item['title'],'at_us':published,
                                         'end_us':observed,'source':item['url'],'instruments':[]})
                release_news={'status':news.get('status','unavailable'),'known_releases':len(releases),
                              'scope':'Known published official releases only. The protection window includes first observation time; source delay is not a market forecast. Incomplete feeds do not certify complete calendar coverage.'}
            context=(self.reaction_provider(candidate['instrument'],stamp) if candidate and (required or data['settings'].get('official_release_guard',True))
                     and data['settings'].get('post_news_checks',True) and self.reaction_provider else None)
            result=assess({**data['settings'],'_calendar_reviewed_us':data.get('calendar_reviewed_us',0),
                          '_automatic_calendar':automatic,'_post_news_context':context,
                          '_official_release_events':releases,'_release_news':release_news},data['accounts'],candidate,stamp)
            if candidate and self.execution_provider:
                execution=self.execution_provider(candidate,stamp)
                result['execution_costs']=execution
                result['reasons']=list(dict.fromkeys(result['reasons']+execution.get('reasons',[])))
                result['valid_until_us']=min(result['valid_until_us'],execution['valid_until_us'])
                if result['reasons']:result['status']='blocked'
            result['pending_entry_reservations']=len(rows)
            return result

    def admit(self,owner,candidate,now=None):
        """Reserve simultaneous alert budgets until the next account declaration.

        Reservations are not broker positions. Never expire one into assumed
        free capital while an account declaration still appears fresh.
        """
        with self.workspace.lock,self.workspace.db:
            result=self.evaluate(owner,candidate,now)
            if result['status']=='within_declared_limits' and result.get('scenario_loss') is not None:
                source=candidate.get('source_id',candidate['id'])
                self.workspace.db.execute('INSERT OR IGNORE INTO signal_reservations VALUES(?,?,?,?)',
                    (owner,result['profile_id'],source,result['scenario_loss']))
            return result
