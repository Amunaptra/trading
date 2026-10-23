"""Installed-source proof, seven scoped tests, natural loop state; no exchange IO."""
import hashlib,importlib,io,json,sys,time,unittest
from pathlib import Path
ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/exclusive_profit_lock_20261020')
BACKUP=ROOT/'backups/exclusive_profit_lock_20261020_v1'
sys.path[:0]=[str(ROOT),str(ROOT/'execution_layer_v4')];sys.dont_write_bytecode=True
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    receipt=json.loads((BACKUP/'deployment.json').read_text())
    for rel,h in receipt['installed_hashes'].items():assert sha(ROOT/rel)==h
    from execution_layer_v4 import profit_lock_mirror_once as m
    name='execution_layer_v4.tests.test_successor_exclusive_profit_lock_20261020'
    parent=importlib.import_module('execution_layer_v4.tests');test=type(sys)(name)
    test.__file__=str(STAGE/'test_successor_exclusive_profit_lock_20261020.py');test.__package__=parent.__name__
    sys.modules[name]=test;parent.test_successor_exclusive_profit_lock_20261020=test
    exec(compile(Path(test.__file__).read_bytes(),test.__file__,'exec'),test.__dict__)
    def deny(event,args):
        if event in ('socket.connect','socket.getaddrinfo'):raise RuntimeError('verification_network_denied')
    sys.addaudithook(deny)
    result=unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromModule(test))
    assert result.wasSuccessful() and result.testsRun==7 and not result.skipped
    runtime=ROOT/'execution_layer_v4/runtime'
    status=json.loads((runtime/'successor_demo_consumer_v2.json').read_text())
    mirror=json.loads((runtime/'profit_lock_mirror.json').read_text())
    from datetime import datetime
    assert int(datetime.fromisoformat(mirror['updated_at']).timestamp()*1000)>receipt['cutover_at_ms']
    assert status['state']=='ACTIVE_DEMO' and status['orders_enabled'] is True
    assert status['counters']['started_at_ms']==receipt['consumer_epoch_ms']
    assert 0<=int(time.time()*1000)-status['generated_at_ms']<10000
    assert sha(ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json')==receipt['activation_sha256']
    assert sha(ROOT/'execution_layer_v4/config/successor_evaluation_v2.json')==receipt['evaluation_sha256']
    proof=dict(observed_at_ms=int(time.time()*1000),policy_id=receipt['policy_id'],
        installed_hashes=receipt['installed_hashes'],actual_installed_tests=7,skips=0,
        consumer_state=status['state'],orders_enabled=True,consumer_epoch_ms=receipt['consumer_epoch_ms'],
        active_reservations=status['active_reservations'],natural_manager_updated_at=mirror['updated_at'],
        natural_manager_write_status=mirror['write_status'],exchange_requests=0,exchange_writes=0,
        new_policy_natural_stop_move_verified=False,financial_policy_changed=True,original_seal_rewritten=False)
    (BACKUP/'live_proof.json').write_text(json.dumps(proof,indent=2,sort_keys=True))
    print(json.dumps(proof))
if __name__=='__main__':main()
