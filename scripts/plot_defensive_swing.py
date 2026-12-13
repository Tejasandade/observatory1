"""Static, exportable evidence figure from frozen results; no model fitting."""
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.study_defensive_swing import DEST, checked, digest


def main():
    r=checked(DEST/'report.json');a=checked(DEST/'execution-audit.json')
    primary=r['cohorts']['spot_transfer']['results']
    cases=[('Swing: extra execution allowance',a['results']['allowance_base_timing'],'#2264a0','-'),
           ('Swing: doubled costs + delay + carry',a['results']['double_allowance_delayed_high_carry'],'#c16c1c','-'),
           ('Always long: same volatility budget',primary['vol_long_control']['base'],'#72777b','--')]
    fig,(ax,dd)=plt.subplots(2,1,figsize=(10,6.6),height_ratios=[2,1],sharex=True)
    for label,item,color,style in cases:
        with gzip.open(DEST/item['file'],'rt') as f:p=json.load(f)
        if digest(p)!=item['path_checksum']:raise ValueError('Frozen chart input changed')
        times=[datetime.fromtimestamp(h['time_us']/1e6,timezone.utc) for h in p['history']]
        eq=[h['equity'] for h in p['history']];peak=10000.;draw=[]
        for e in eq:peak=max(peak,e);draw.append(100*(e/peak-1))
        ax.plot(times,eq,label=label,color=color,linestyle=style,linewidth=1.3)
        dd.plot(times,draw,color=color,linestyle=style,linewidth=1.)
    ax.axhline(10000,color='#b3b6b8',linewidth=.7)
    ax.set_ylabel('Modeled equity (USD; initial 10,000)');dd.set_ylabel('Closing drawdown (%)')
    ax.legend(loc='upper left',fontsize=8,frameon=False)
    for area in (ax,dd):
        area.grid(axis='y',color='#e1e3e5',linewidth=.6)
        area.spines[['right','top']].set_visible(False)
        area.tick_params(labelsize=8)
    dd.xaxis.set_major_locator(mdates.YearLocator());dd.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
    fig.suptitle('Fixed defensive swing rule | 8 May 2021 – 31 December 2025',fontsize=12,x=.11,ha='left')
    fig.text(.11,.91,'BTC + PAXG spot-price research with hypothetical Delta fees and adverse carry',fontsize=9,color='#444444')
    fig.text(.11,.035,'Positive historical PnL; statistical profit gate did not pass. Reused prices, not untouched validation.\n'
             'Spot/perpetual basis, historical execution and funding settlements are not established. No live trading.',fontsize=8,color='#444444')
    fig.subplots_adjust(left=.11,right=.98,top=.87,bottom=.15,hspace=.13)
    fig.savefig(DEST/'equity-and-drawdown.png',dpi=145)
    plt.close(fig)


if __name__=='__main__':main()
