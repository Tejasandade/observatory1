"""Versioned grid-correction rerun; preserves the initial negative experiment."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import scripts.study_breakout_admission as study
from gold_observatory import breakout_admission_v2 as corrected

study.VERSION=corrected.VERSION
study.proposals=corrected.proposals
study.DEST=ROOT/'artifacts/breakout-admission-20261102-v1_1'
study.CODE+=['gold_observatory/breakout_admission_v2.py','scripts/study_breakout_admission_v2.py']

if __name__=='__main__':study.main()
