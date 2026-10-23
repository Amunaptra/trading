"""Image regression suite for exact staged ledger quarantine; no live writes."""
import hashlib,importlib,json,sys,unittest
from pathlib import Path
ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/reset_quarantine_20261020')
sys.path.insert(0,str(ROOT));sys.dont_write_bytecode=True
TESTS=['test_successor_allocation_v2','test_successor_v4_intent_v2','test_successor_dispatch_v2',
 'test_successor_reservations_v2','test_successor_exit_execution_v2','test_successor_exit_race_v2',
 'test_successor_protection_v2','test_successor_partial_exit_v2','test_successor_emergency_recovery_v1',
 'test_emergency_rejection_evidence_20261019','test_successor_consumer_batch_v2',
 'test_successor_consumer_parallel_v2','test_successor_full_consumer_v2','test_successor_management_steps_v2',
 'test_successor_stop_moves_v2','test_successor_exit_observations_v1','test_successor_protection_lot_v2',
 'test_successor_reset_quarantine_v1']

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def deny(event,args):
    if event in ('socket.connect','socket.getaddrinfo'):raise RuntimeError('tests_network_denied')
    if event=='open':
        name,mode,flags=args
        if isinstance(name,(str,bytes)) and Path(name).resolve().is_relative_to(ROOT) and ((flags or 0)&3 or (flags or 0)&512):
            raise RuntimeError('tests_production_writes_denied')

def main():
    relative='execution_layer_v4/src/successor_reservations_v2.py'
    before={r:sha(ROOT/r) for r in (relative,'execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json','execution_layer_v4/config/successor_evaluation_v2.json')}
    assert before[relative]=='51708b3d495cd92ab8afdb009a5fe9a47c65a63fc25467d96cc94494e4eed355'
    source=(STAGE/'successor_reservations_v2.py').read_bytes()
    sys.addaudithook(deny)
    package=importlib.import_module('execution_layer_v4.src')
    name='execution_layer_v4.src.successor_reservations_v2';module=type(sys)(name)
    module.__file__=str(ROOT/relative);module.__package__='execution_layer_v4.src'
    sys.modules[name]=module;package.successor_reservations_v2=module
    exec(compile(source,str(ROOT/relative),'exec'),module.__dict__)
    for extra in ('reconcile_bome_reset_20261020','test_reconcile_bome_reset_20261020'):
        name='tools.'+extra;package=importlib.import_module('tools');m=type(sys)(name)
        m.__file__=str(ROOT/'tools'/(extra+'.py'));m.__package__='tools'
        sys.modules[name]=m;setattr(package,extra,m)
        exec(compile((STAGE/(extra+'.py')).read_bytes(),m.__file__,'exec'),m.__dict__)
    test_name='execution_layer_v4.tests.test_successor_reset_quarantine_v1'
    package=importlib.import_module('execution_layer_v4.tests');test=type(sys)(test_name)
    test.__file__=str(ROOT/'execution_layer_v4/tests/test_successor_reset_quarantine_v1.py');test.__package__=package.__name__
    sys.modules[test_name]=test;package.test_successor_reset_quarantine_v1=test
    exec(compile((STAGE/'test_successor_reset_quarantine_v1.py').read_bytes(),test.__file__,'exec'),test.__dict__)
    suite=unittest.defaultTestLoader.loadTestsFromNames(['execution_layer_v4.tests.'+n for n in TESTS])
    suite.addTests(unittest.defaultTestLoader.loadTestsFromName('tools.test_reconcile_bome_reset_20261020'))
    with (STAGE/'tests.txt').open('w') as stream:r=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    proof=dict(passed=r.wasSuccessful() and not r.skipped,tests=r.testsRun,skips=len(r.skipped),
        failures=len(r.failures),errors=len(r.errors),before=before,
        installed_candidate_sha256=hashlib.sha256(source).hexdigest(),
        reset_reconciler_sha256=sha(STAGE/'reconcile_bome_reset_20261020.py'),
        test_sha256=sha(STAGE/'test_successor_reset_quarantine_v1.py'),network_denied=True,production_writes_denied=True,
        production_unchanged=all(sha(ROOT/rel)==value for rel,value in before.items()))
    (STAGE/'tests.json').write_text(json.dumps(proof,indent=2,sort_keys=True));print(json.dumps(proof))
    if not proof['passed'] or not proof['production_unchanged']:raise SystemExit(1)

if __name__=='__main__':main()
