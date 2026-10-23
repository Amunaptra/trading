"""Installed-function Linux tests only; no lifecycle.main/API/restart invocation."""
import hashlib
import importlib
import json
import os
from pathlib import Path
import socket
import sys
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_closed_projection_deploy_20261018')
TESTS=Path('/tmp/successor_closed_projection_20261018/tests')
NEW='13d6868b4ac7202000470d6816205ef849c5c4c8fc2f6007221d27abfcf9126a'


def deny(*args,**kwargs):raise AssertionError('network_forbidden_in_installed_tests')


def main():
    socket.socket.connect=deny;socket.socket.connect_ex=deny;socket.create_connection=deny
    sys.path[:0]=[str(ROOT),str(ROOT/'execution_layer_v4/src')]
    os.environ['GRAVITY_EVIDENCE_ROOT']=str(ROOT)
    import execution_layer_v4.lifecycle_reconcile_once as installed
    path=Path(installed.__file__)
    if path!=ROOT/'execution_layer_v4/lifecycle_reconcile_once.py' or hashlib.sha256(path.read_bytes()).hexdigest()!=NEW:
        raise ValueError('actual_installed_module_required')
    import execution_layer_v4.tests
    execution_layer_v4.tests.__path__=[str(TESTS),*execution_layer_v4.tests.__path__]
    suite=unittest.TestSuite()
    for name in ('test_successor_closed_lifecycle_projection','test_cpc_lifecycle_projection','test_lifecycle_publication_guard'):
        module=importlib.import_module('execution_layer_v4.tests.'+name)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    legacy=importlib.import_module('execution_layer_v4.tests.test_strategy_trail_lifecycle')
    for name in sorted(n for n in vars(legacy) if n.startswith('test_')):
        suite.addTest(unittest.FunctionTestCase(getattr(legacy,name),description=name))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or result.testsRun!=29:raise AssertionError('all29_installed_tests_required')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=NEW:raise ValueError('installed_changed_during_test')
    proof=dict(actual_imported_file=str(path),installed_sha256=NEW,tests_run=29,skipped=0,errors=0,failures=0,
               exchange_requests=0,order_writes=0,runtime_changes=0,restarts=0,
               fixture_not_natural_market_closure=True,economic_cure_established=False)
    with (STAGE/'installed_tests_v1.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
