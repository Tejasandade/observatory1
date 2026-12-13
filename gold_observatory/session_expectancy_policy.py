"""Net expectancy admission; win probability is descriptive, never direction."""
import math
from .session_net_engine import HOUR, SETTINGS

VERSION='session-expectancy-admission-v1'


def select(rows,expected,probabilities,lower,upper,scenario):
    if not len(rows)==len(expected)==len(probabilities):raise ValueError('Prediction alignment differs')
    choices={};last_decision=upper-(SETTINGS['holding_hours']+scenario['lag_hours'])*HOUR
    for row,net,prob in zip(rows,expected,probabilities):
        if not lower<=row['event_us']<last_decision:continue
        if not math.isfinite(net) or not math.isfinite(prob) or not 0<=prob<=1:raise ValueError('Invalid prediction')
        if net<SETTINGS['minimum_expected_net_r']:continue
        key=(row['market'],row['event_us']);prior=choices.get(key)
        # Never inspect either future action payoff when selecting a side.
        if prior is None or (net,row['side'])>(prior[1],prior[0]['side']):choices[key]=(row,float(net),float(prob))
    busy={};output=[];rejected=overlap=0
    for row,net,prob in sorted(choices.values(),key=lambda x:(x[0]['event_us'],x[0]['market'])):
        if row['event_us']<busy.get(row['market'],0):overlap+=1;continue
        trade=row['trade']
        if not trade:rejected+=1;continue
        busy[row['market']]=trade['exit_us']
        output.append({**trade,'predicted_net_r':net,'probability_positive_net':prob,
                       'probability_is_candle_direction':False})
    return output,{'selected_fill_rejected':rejected,'overlap_skipped':overlap}
