"""Invoke installed write branches on actual owner with network denied."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path('/srv/ai-server/trading')
BACKUP=ROOT/'backups/successor_management_hold_20261019T172314Z'


def main():
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'execution_layer_v4/src'))
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4 import protect_position_once as protector
    from execution_layer_v4 import profit_lock_mirror_once as manager
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    runtime=ROOT/'execution_layer_v4/runtime'
    with maintenance_lock():
        deployment=json.loads((BACKUP/'deployment.json').read_text())
        assert all(hashlib.sha256((ROOT/r).read_bytes()).hexdigest()==v for r,v in deployment['installed_hashes'].items())
        matched=next(r for r in json.loads((runtime/'positions_state.json').read_text())['positions'] if r['symbol']=='BOMEUSDT')
        mirrored=next(r for r in json.loads((runtime/'profit_lock_mirror.json').read_text())['positions'] if r['symbol']=='BOMEUSDT')
        def deny(event,args):
            if event in ('socket.connect','socket.getaddrinfo'):raise RuntimeError('live_proof_network_denied')
        sys.addaudithook(deny)
        protection=protector.submit_protection(settings,{},matched,{})
        updates=manager.apply_recommended_stop_updates(settings,[mirrored],{})
        assert protection['reason']=='successor_emergency_owner_recovery_hold'
        assert len(updates)==1 and updates[0]['reason']=='successor_emergency_owner_recovery_hold'
        status=json.loads((runtime/'successor_demo_consumer_v2.json').read_text())
        assert status['state']=='ENTRY_PAUSED_RECOVERY_REQUIRED' and status['orders_enabled'] is False
        proof=dict(observed_at_ms=int(time.time()*1000),source_hashes_verified=True,network_denied=True,
            protection_result=protection,profit_lock_result=updates,exchange_posts=0,exchange_cancels=0,
            consumer_epoch_ms=status['counters']['started_at_ms'],consumer_state=status['state'],
            consumer_pid=status['demo_quotes']['price_evidence']['process_id'],strategy_policy_changed=False)
        atomic(BACKUP/'live_proof.json',proof)
    print(json.dumps(proof))


if __name__=='__main__':main()
