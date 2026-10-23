"""Linux staging-only regression/replay. Never invokes lifecycle.main or APIs."""
import hashlib
import importlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_closed_projection_20261018')
LIVE=ROOT/'execution_layer_v4/lifecycle_reconcile_once.py'
BASE_SHA='3c0d0c6ee80690cf9977768b8585279c9b86fc07bbea76631372b685df2ff428'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def deny_network(*args,**kwargs):
    raise AssertionError('network_forbidden_in_cold_test')


def main():
    if sha(LIVE)!=BASE_SHA:
        raise ValueError('live_baseline_drift_no_test_claim')
    socket.socket.connect=deny_network
    socket.socket.connect_ex=deny_network
    socket.create_connection=deny_network
    os.environ['GRAVITY_EVIDENCE_ROOT']=str(ROOT)
    sys.path[:0]=[str(ROOT),str(ROOT/'execution_layer_v4/src')]
    import execution_layer_v4
    execution_layer_v4.__path__=[str(STAGE),*execution_layer_v4.__path__]
    import execution_layer_v4.tests
    execution_layer_v4.tests.__path__=[str(STAGE/'tests'),*execution_layer_v4.tests.__path__]
    suite=unittest.TestSuite()
    for name in ('test_successor_closed_lifecycle_projection','test_cpc_lifecycle_projection','test_lifecycle_publication_guard'):
        module=importlib.import_module('execution_layer_v4.tests.'+name)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    legacy=importlib.import_module('execution_layer_v4.tests.test_strategy_trail_lifecycle')
    for name in sorted(n for n in vars(legacy) if n.startswith('test_')):
        suite.addTest(unittest.FunctionTestCase(getattr(legacy,name),description=name))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or result.testsRun!=29:
        raise AssertionError('complete_linux_suite_required')
    module=importlib.import_module('execution_layer_v4.lifecycle_reconcile_once')
    spec=importlib.util.spec_from_file_location('unchanged_live_lifecycle',LIVE)
    baseline=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    test_module=importlib.import_module('execution_layer_v4.tests.test_successor_closed_lifecycle_projection')
    case=test_module.ClosedSuccessorProjectionTests()
    case.setUp()
    try:
        before=sha(case.ledger)
        old_hold,old_rows,old_guard=baseline.hold_transient_empty_position_read(case.path,[],[],case.status)
        new_hold,new_rows,new_guard=module.hold_transient_empty_position_read(case.path,[],[],case.status,owner_ledger_path=case.ledger)
        module.validate_closed_owner_projection(case.ledger,new_guard)
        if not old_hold or len(old_rows)!=1 or new_hold or new_rows or sha(case.ledger)!=before:
            raise AssertionError('actual_bat_replay_did_not_distinguish_fix')
        replay=dict(candidate_id=case.item['candidate'],old_held=old_hold,old_count=len(old_rows),
                    old_hold_limit=old_guard['empty_hold_limit'],new_held=new_hold,new_count=len(new_rows),
                    new_reason=new_guard['reason'],fixture_database_unchanged=True)
    finally:
        case.doCleanups()
    if sha(LIVE)!=BASE_SHA:
        raise ValueError('live_baseline_changed_during_cold_test')
    proof=dict(tests_run=result.testsRun,skipped=len(result.skipped),failures=len(result.failures),
               errors=len(result.errors),live_base_sha256=BASE_SHA,staged_sha256=sha(STAGE/'lifecycle_reconcile_once.py'),
               replay=replay,network_calls_allowed=False,production_changes=0,financial_writes=0,
               live_fix_claim=False,economic_cure_established=False)
    with (STAGE/'verification_v1.json').open('x') as stream:
        json.dump(proof,stream,indent=2,sort_keys=True)
    print(json.dumps(proof,sort_keys=True))


if __name__=='__main__':
    main()
