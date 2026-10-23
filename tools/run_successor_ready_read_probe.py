"""Cold proof, no financial module changes or real exchange capability."""
from pathlib import Path
import sys
import hashlib
import json
import unittest
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.test_successor_ready_read_scheduling import SchedulingTests


def main():
    source=ROOT/'execution_layer_v4/successor_demo_consumer_v2.py'
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    if sha(source)!='ec7e28353f0e5da8bc8b5a13d075337f0e5348de6f9abb819d4a0551828136e4':raise ValueError('consumer_drift')
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(SchedulingTests))
    if not result.wasSuccessful() or result.testsRun!=2 or result.skipped:raise ValueError('both_scheduling_tests_required')
    cases=[]
    for hold in (3000,16000):
        probe=SchedulingTests('test_ready_job_waits_for_first_protection')
        try:cases.append(probe.simulate(hold))
        finally:probe.doCleanups()
    proof=dict(cases=cases,consumer_sha256=sha(source),test_sha256=sha(Path(sys.modules[SchedulingTests.__module__].__file__)),
        actual_current_consumer_executed_with_fake_gateway=True,live_failure_attribution_proved=False,
        original_protection_not_abandoned=True,financial_changes=0,runtime_authority='NONE')
    output=STAGE/'successor_ready_read_scheduling_probe_20261013_v1.json'
    with output.open('x',encoding='utf-8',newline='\n') as f:json.dump(proof,f,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
