"""Explicitly invoked read-only MT5 export. No login credentials or order submission.

Requires a selected terminal/account and verified reset/high-water baselines.
Do not schedule this against a real account until its identity is configured.
"""
import argparse,json,os,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gold_observatory.account_import import mt5_export
from gold_observatory.signal_policy import FirmProfile
from gold_observatory.models import now_us

def main():
 p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--profile',required=True);p.add_argument('--baselines',required=True);p.add_argument('--output',default='.secrets/account-exports/current.json');a=p.parse_args()
 config=json.loads(Path(a.config).read_text(encoding='utf-8'));profile=FirmProfile.model_validate(json.loads(Path(a.profile).read_text(encoding='utf-8'))).model_dump();baselines=json.loads(Path(a.baselines).read_text(encoding='utf-8'))
 if 'package_path' in config:sys.path.insert(0,str(Path(config['package_path']).resolve()))
 import MetaTrader5 as api
 if not api.initialize(config['terminal'],timeout=10000):raise RuntimeError('Unable to attach to the selected terminal; no account data exported')
 try:
  result=mt5_export(api,profile,baselines,config['expected_login'],config['server'],config['cost_per_lot'],now_us)
 finally:api.shutdown()
 target=Path(a.output);target.parent.mkdir(parents=True,exist_ok=True);fd,name=tempfile.mkstemp(prefix='account-',dir=target.parent)
 try:
  with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(result,f,allow_nan=False);f.flush();os.fsync(f.fileno())
  Path(name).chmod(0o600);Path(name).replace(target)
 finally:Path(name).unlink(missing_ok=True)
 print('Read-only account snapshot written. It contains private account data; import it only into the matching profile.')
if __name__=='__main__':main()
