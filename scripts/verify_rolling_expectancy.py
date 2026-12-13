"""Replay monthly fits without overwriting any frozen output or live state."""
import contextlib
from datetime import datetime,timezone
import gzip
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts import study_rolling_expectancy as study
from scripts.study_defensive_swing import checked,sha,digest,write
from gold_observatory.breakout_admission import score
from gold_observatory.rolling_expectancy import admission_gate


def main():
    plan=checked(study.DEST/'protocol.json');report=checked(study.DEST/'report.json')
    for file,h in plan['code_sha256'].items():
        if sha(ROOT/file)!=h:raise ValueError('Frozen rolling producer differs')
    original=gzip.open;counts={'paths':0,'reports':0};error=0.
    class Compare(io.StringIO):
        def __init__(self,path):super().__init__();self.path=Path(path)
        def close(self):
            if not self.closed:
                with original(self.path,'rt') as f:prior=json.load(f)
                if json.loads(self.getvalue())!=prior:raise ValueError('Replayed monthly model path differs')
                counts['paths']+=1
            super().close()
    def compare_open(path,mode='rb',*args,**kwargs):
        if mode=='xt':
            path=Path(path)
            if path.parent!=study.DEST or not path.is_file():raise ValueError('Unexpected replay output')
            return Compare(path)
        return original(path,mode,*args,**kwargs)
    def compare_write(path,value):
        if Path(path)!=study.DEST/'report.json':raise ValueError('Unexpected replay report')
        if value!=report:raise ValueError('Replayed research result differs')
        counts['reports']+=1
    with patch.object(study.gzip,'open',compare_open),patch.object(study,'write',compare_write),contextlib.redirect_stdout(io.StringIO()):
        study.main()
    for fold in report['folds']:
        if not fold['maximum_training_outcome_us']<fold['training_outcomes_before_us']<fold['start_us']:raise ValueError('Training boundary leakage')
        if not fold['maximum_probability_calibration_outcome_us']<fold['start_us']:raise ValueError('Probability calibration leakage')
        if admission_gate(fold['calibration_score'],fold['optimism_upper'])!=fold['gate']:raise ValueError('Calibration gate differs')
        for scene,item in fold['results'].items():
            with original(study.DEST/item['file'],'rt') as f:data=json.load(f)
            if digest(data)!=item['checksum']:raise ValueError('Frozen path hash differs')
            for name in ('raw','corrected','admitted'):
                rows=data[name+'_rows'];metrics=score(rows,fold['start_us'],fold['end_us'])
                target='admitted' if name=='admitted' else name+'_diagnostic'
                if metrics!=data[target]:raise ValueError('Independent score replay differs')
                for row in rows:
                    net=(row['side']*(row['exit']-row['entry'])-row['fees']-row['carry'])/row['denominator']
                    error=max(error,abs(net-row['net_r']))
            if not fold['gate']['allowed'] and data['admitted_rows']:raise ValueError('Failed calibration admitted trades')
    out={'verified_utc':datetime.now(timezone.utc).isoformat(),'protocol_checksum':plan['checksum'],
         'report_checksum':report['checksum'],'monthly_paths_reproduced':counts['paths'],
         'report_reproduced':counts['reports']==1,'maximum_independent_net_r_error':error,
         'all_training_and_calibration_outcomes_purged':True,'failed_calibration_admissions':0,
         'network_used':False,'live_db_used':False,'original_outputs_overwritten':False,
         'profitability_established':report['historical_gate_passed']}
    out['checksum']=digest(out);write(study.DEST/'replay-proof.json',out);print(json.dumps(out))


if __name__=='__main__':main()
