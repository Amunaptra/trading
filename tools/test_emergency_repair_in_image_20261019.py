"""Exact candidate bytes, actual manager image, no network or production writes."""
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/successor_emergency_repair_20261019')
sys.path.insert(0,str(ROOT));sys.dont_write_bytecode=True
SOURCES=[('execution_layer_v4.src.successor_emergency_recovery_v1','execution_layer_v4/src/successor_emergency_recovery_v1.py'),
 ('execution_layer_v4.src.successor_reservations_v2','execution_layer_v4/src/successor_reservations_v2.py'),
 ('execution_layer_v4.successor_demo_gateway_v2','execution_layer_v4/successor_demo_gateway_v2.py'),
 ('execution_layer_v4.src.successor_dispatch_v2','execution_layer_v4/src/successor_dispatch_v2.py'),
 ('execution_layer_v4.successor_demo_consumer_v2','execution_layer_v4/successor_demo_consumer_v2.py')]
TESTS=['test_successor_allocation_v2','test_successor_v4_intent_v2','test_successor_dispatch_v2',
 'test_successor_reservations_v2','test_successor_exit_execution_v2','test_successor_exit_race_v2',
 'test_successor_protection_v2','test_successor_partial_exit_v2','test_successor_emergency_recovery_v1',
 'test_emergency_rejection_evidence_20261019','test_successor_consumer_batch_v2',
 'test_successor_consumer_parallel_v2','test_successor_full_consumer_v2','test_successor_management_steps_v2',
 'test_successor_stop_moves_v2','test_successor_exit_observations_v1','test_successor_protection_lot_v2']


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def deny(event,args):
    if event in ('socket.connect','socket.getaddrinfo'):raise RuntimeError('repair_tests_network_denied')
    if event=='open':
        name,mode,flags=args
        if isinstance(name,(str,bytes)) and Path(name).resolve().is_relative_to(ROOT) and ((flags or 0)&3 or (flags or 0)&512):
            raise RuntimeError('repair_tests_production_writes_denied')


def main():
    pinned=[rel for _,rel in SOURCES]+['execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json','execution_layer_v4/config/successor_evaluation_v2.json']
    before={rel:sha(ROOT/rel) for rel in pinned}
    assert before[SOURCES[0][1]] is None,'unexpected_existing_helper'
    hashes={};sys.addaudithook(deny)
    files=SOURCES+[('execution_layer_v4.tests.'+name,'execution_layer_v4/tests/'+name+'.py') for name in TESTS]
    for name,relative in files:
        parent,attribute=name.rsplit('.',1);package=importlib.import_module(parent)
        source=(STAGE/Path(relative).name).read_bytes()
        module=type(sys)(name);module.__file__=str(ROOT/relative);module.__package__=parent
        sys.modules[name]=module;setattr(package,attribute,module)
        exec(compile(source,str(ROOT/relative),'exec'),module.__dict__)
        hashes[relative]=hashlib.sha256(source).hexdigest()
    suite=unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.'+name for name in TESTS])
    with (STAGE/'linux-tests.txt').open('w') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    after={rel:sha(ROOT/rel) for rel in pinned}
    proof=dict(passed=result.wasSuccessful() and not result.skipped,tests=result.testsRun,
        skips=len(result.skipped),failures=len(result.failures),errors=len(result.errors),
        before_hashes=before,staged_hashes=hashes,production_unchanged=before==after,
        network_denied=True,production_writes_denied=True,
        financial_execution_repair=True,strategy_policy_changed=False,actual_exchange_acceptance=False)
    (STAGE/'tests.json').write_text(json.dumps(proof,sort_keys=True,indent=2));print(json.dumps(proof))
    if not proof['passed'] or before!=after:raise SystemExit(1)


if __name__=='__main__':main()
