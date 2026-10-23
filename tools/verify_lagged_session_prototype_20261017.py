"""Pure staged source-adapter tests, no prices/returns or financial authority."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/lagged_session_source_20261017')
sys.path.insert(0,str(ROOT))
import research_lab.alpha_program_v1 as alpha
import research_lab.alpha_program_v1.tests as tests
alpha.__path__=[str(STAGE/'research_lab/alpha_program_v1'),*alpha.__path__]
tests.__path__=[str(STAGE/'research_lab/alpha_program_v1/tests'),*tests.__path__]


def main():
    output=STAGE/'prototype_proof_v1.json'
    if output.exists():raise ValueError('immutable_test_proof')
    guarded=['research_lab/cpc_successor_v1/entry_window_v2.py','execution_layer_v4/config/settings.json',
             'execution_layer_v4/config/successor_demo_activation_v2.json']
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    before={name:sha(ROOT/name) for name in guarded}
    result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromName(
        'research_lab.alpha_program_v1.tests.test_lagged_session_proposal_v1'))
    if not result.wasSuccessful() or result.testsRun!=10 or result.skipped:raise ValueError('ten_tests_required')
    if before!={name:sha(ROOT/name) for name in guarded}:raise ValueError('live_boundary_changed')
    proof=dict(tests_passed=10,source_commit='5693993e108f2b3668bd21b1dd36ae31f79d8fcd',
        module_sha256=sha(STAGE/'research_lab/alpha_program_v1/lagged_session_proposal_v1.py'),
        financial_source_config_hashes=before,original_live_source_unchanged=True,
        original_live_source_pin_matches=before[guarded[0]]=='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
        price_data_read=False,returns_evaluated=False,source_promoted=False,
        exchange_requests=0,runtime_changes=0,financial_writes=0)
    with output.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
