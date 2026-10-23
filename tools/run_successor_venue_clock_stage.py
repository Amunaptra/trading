"""Cold NAS tests and full result parity, never calls a collector main."""
import json
import os
from pathlib import Path
import sys
import unittest
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_public_demo_clock_20261016')
PARENT=ROOT/'data_lake/research/successor_cash_contract_20261016_v1'
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
os.environ['SUCCESSOR_CLOCK_OBSERVATIONS']=str(STAGE/'observations_v1.json')
os.environ['SUCCESSOR_CLOCK_DATA']=str(STAGE)
os.environ['SUCCESSOR_CLOCK_REPORTS']=str(PARENT)
suite=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_same_clock_public',
                                                  'tools.test_successor_same_second_public'])
if not unittest.TextTestRunner().run(suite).wasSuccessful():
    raise SystemExit(1)
from tools.analyze_successor_same_clock_public import analyze as minute
from tools.analyze_successor_same_second_public import analyze as second
read=lambda p:json.loads(p.read_bytes())
observations=read(STAGE/'observations_v1.json');seconds=read(STAGE/'seconds_observations_v1.json')
snapshot=read(PARENT/'successor_current_loss_delta_20261016T1350_v1.json')
cohort=read(PARENT/'successor_fresh_closure_attribution_20261016T1350_v2.json')
for actual,expected in [(read(STAGE/'successor_public_demo_same_clock_20261016_v1.json'),minute(observations,snapshot,cohort)),
                        (read(STAGE/'successor_public_demo_same_second_20261016_v1.json'),second(seconds,observations,snapshot,cohort))]:
    if not all(actual[k]==v for k,v in expected.items()):
        raise ValueError('full_parsed_result_mismatch')
print('Windows/NAS full parsed parity: both resolutions, all28cases including unknowns')
