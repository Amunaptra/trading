"""Run the existing Linux acceptance suite against isolated staged TP helpers.

No canonical code, activation, ledger, process or exchange modifications.
"""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import sys
import types
import unittest


def main():
    root=Path('/srv/ai-server/trading');stage=Path('/tmp/successor_tp_stage')
    seal=json.loads((root/'backups/successor_tp_transport_20261006T113636Z/tests.json').read_text())
    for name,expected in seal['hashes'].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('current_acceptance_code_drift:'+name)
    baseline=dict(seal['hashes'])
    baseline['execution_layer_v4/profit_lock_mirror_once.py']=hashlib.sha256((root/'execution_layer_v4/profit_lock_mirror_once.py').read_bytes()).hexdigest()
    names={
        'execution_layer_v4.src.successor_exit_execution_v2':'execution_layer_v4/src/successor_exit_execution_v2.py',
        'execution_layer_v4.src.successor_demo_binding_v2':'execution_layer_v4/src/successor_demo_binding_v2.py',
        'execution_layer_v4.src.successor_v4_intent_v2':'execution_layer_v4/src/successor_v4_intent_v2.py',
        'execution_layer_v4.src.successor_reservations_v2':'execution_layer_v4/src/successor_reservations_v2.py',
        'execution_layer_v4.protect_position_once':'execution_layer_v4/protect_position_once.py',
        'execution_layer_v4.profit_lock_mirror_once':'execution_layer_v4/profit_lock_mirror_once.py',
        'execution_layer_v4.successor_demo_gateway_v2':'execution_layer_v4/successor_demo_gateway_v2.py',
        'execution_layer_v4.src.successor_dispatch_v2':'execution_layer_v4/src/successor_dispatch_v2.py',
        'execution_layer_v4.successor_demo_consumer_v2':'execution_layer_v4/successor_demo_consumer_v2.py',
        'execution_layer_v4.tests.test_successor_exit_execution_v2':'execution_layer_v4/tests/test_successor_exit_execution_v2.py',
        'execution_layer_v4.tests.test_successor_partial_exit_v2':'execution_layer_v4/tests/test_successor_partial_exit_v2.py',
    }
    hashes={}
    for module_name,relative in names.items():
        source=(stage/Path(relative).name).read_bytes()
        parent_name,attribute=module_name.rsplit('.',1)
        parent=importlib.import_module(parent_name)
        module=types.ModuleType(module_name);module.__file__=str(root/relative);module.__package__=parent_name
        sys.modules[module_name]=module;setattr(parent,attribute,module)
        exec(compile(source,str(root/relative),'exec'),module.__dict__)
        hashes[relative]=hashlib.sha256(source).hexdigest()
    modules=list(dict.fromkeys(seal['modules']+[
        'execution_layer_v4.tests.test_successor_protection_v2',
        'execution_layer_v4.tests.test_successor_v4_intent_v2',
        'execution_layer_v4.tests.test_successor_exit_execution_v2',
        'execution_layer_v4.tests.test_successor_partial_exit_v2',
    ]))
    folder=root/'backups'/('successor_tp_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir()
    suite=unittest.defaultTestLoader.loadTestsFromNames(modules)
    with (folder/'linux-tests.txt').open('w') as output:
        result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    report=dict(passed=result.wasSuccessful() and not result.skipped,tests=result.testsRun,
        skips=len(result.skipped),hashes=hashes,baseline_hashes=baseline,modules=modules,canonical_code_changed=False,
        activation_changed=False,exchange_writes=0,overall_goal_complete=False,
        applicability='CURRENT_SUCCESSOR_AND_GENERIC_V4; retired CPC fixtures not deployed',
        pending=['dispatcher partial-exit integration','actual triggered LIMIT fill/race/restart acceptance','natural TP cutover'])
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    atomic(folder/'tests.json',report);print(json.dumps(dict(report=str(folder/'tests.json'),**report)))
    if not report['passed']:raise ValueError('staged_tp_acceptance_failed')


if __name__=='__main__':main()
