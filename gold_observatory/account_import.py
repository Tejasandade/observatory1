"""Read-only account export boundary. Imported files are declarations, not attested broker sync."""
from typing import Literal
import math
from pydantic import Field

from .models import StrictModel,digest
from .signal_policy import AccountState,trading_day


class AccountExport(StrictModel):
    schema_version: Literal[1] = 1
    provider: Literal['mt5_read_only','account_export']
    account_ref: str = Field(min_length=1,max_length=120)
    currency: str = Field(pattern=r'^[A-Z]{3}$')
    observed_us: int = Field(gt=0)
    reset_day: str = Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    includes_floating_costs: bool
    includes_all_pending_risk: bool
    state: AccountState


def validate_export(export,profile,now):
    export=AccountExport.model_validate(export)
    if export.currency!=profile['currency']:raise ValueError('Export currency differs from the account profile')
    if not 0<=now-export.observed_us<=profile['snapshot_max_age_s']*1e6:raise ValueError('Account export is stale or future-dated')
    if export.reset_day!=trading_day(profile,now):raise ValueError('Export does not belong to the current firm reset day')
    if not export.includes_floating_costs or not export.includes_all_pending_risk:
        raise ValueError('Export must include floating costs and every open/pending risk')
    return {'state':export.state.model_dump(),'observed_us':export.observed_us,
            'source':'imported_declaration:'+export.provider,'account_ref_hash':digest(export.account_ref)}


def mt5_export(api,profile,baselines,expected_login,expected_server,cost_per_lot,clock):
    """Called by a future private connector after account selection.

    Only getters and the broker's P/L calculator are used. Missing stops,
    unsupported pending orders, incomplete baselines or a changed identity
    refuse the export. This function never initializes or trades an account.
    """
    account=api.account_info()
    if not account or account.login!=expected_login or account.server!=expected_server:
        raise ValueError('Broker identity differs from the selected account')
    if account.currency!=profile['currency']:raise ValueError('Broker currency differs from profile')
    required={'day_start_balance','day_start_equity','peak_eod_balance','peak_equity','trades_today','trading_days','reset_day'}
    if required-set(baselines):raise ValueError('Verified reset/peak/history baselines are incomplete')
    now=clock()
    if baselines['reset_day']!=trading_day(profile,now):raise ValueError('Reset baseline is stale')
    positions=api.positions_get();orders=api.orders_get()
    if positions is None or orders is None:raise ValueError('Broker positions or pending orders unavailable')
    total=0.
    if any(not math.isfinite(v) or v<0 for v in cost_per_lot.values()):raise ValueError('Invalid per-lot costs')
    for p in positions:
        if p.type not in (api.POSITION_TYPE_BUY,api.POSITION_TYPE_SELL):raise ValueError('Unsupported position type')
        if not p.sl or p.symbol not in cost_per_lot:raise ValueError('Every position requires a known protective stop and costs')
        side=api.ORDER_TYPE_BUY if p.type==api.POSITION_TYPE_BUY else api.ORDER_TYPE_SELL
        if p.sl>=p.price_current if side==api.ORDER_TYPE_BUY else p.sl<=p.price_current:
            raise ValueError('Position stop has crossed the observed mark; reconcile the account first')
        pnl=api.order_calc_profit(side,p.symbol,p.volume,p.price_current,p.sl)
        if pnl is None or not math.isfinite(pnl):raise ValueError('Broker stop-risk conversion unavailable')
        total+=max(0,-pnl)+cost_per_lot[p.symbol]*p.volume
    for p in orders:
        buys=(api.ORDER_TYPE_BUY_LIMIT,api.ORDER_TYPE_BUY_STOP)
        sells=(api.ORDER_TYPE_SELL_LIMIT,api.ORDER_TYPE_SELL_STOP)
        if p.type not in buys+sells or not p.sl or p.symbol not in cost_per_lot:raise ValueError('Pending risk has an unsupported type or missing stop/costs')
        side=api.ORDER_TYPE_BUY if p.type in buys else api.ORDER_TYPE_SELL
        if p.sl>=p.price_open if side==api.ORDER_TYPE_BUY else p.sl<=p.price_open:
            raise ValueError('Pending protective stop is on the wrong side')
        pnl=api.order_calc_profit(side,p.symbol,p.volume_current,p.price_open,p.sl)
        if pnl is None or not math.isfinite(pnl):raise ValueError('Pending-order risk conversion unavailable')
        total+=max(0,-pnl)+cost_per_lot[p.symbol]*p.volume_current
    checked=api.account_info()
    if not checked or checked.login!=expected_login or checked.server!=expected_server:raise ValueError('Broker identity changed during export')
    state={k:baselines[k] for k in required-{'reset_day'}}
    state.update(balance=checked.balance,equity=checked.equity,
                 peak_equity=max(baselines['peak_equity'],checked.equity),open_risk=total,
                 correlated_open_risk=total,open_positions=len(positions)+len(orders))
    # Conservatively count all exposures as correlated until actual account
    # position mappings and historical exposure evidence have been verified.
    return AccountExport(provider='mt5_read_only',account_ref=str(expected_login)+'@'+expected_server,
        currency=checked.currency,observed_us=now,reset_day=baselines['reset_day'],
        includes_floating_costs=True,includes_all_pending_risk=True,state=state).model_dump()
