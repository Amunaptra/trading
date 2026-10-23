"""Read existing runtime proof from normal manager cycle, no exchange request."""
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_closed_projection_deploy_20261018')
CONTRACT='successor_closed_owner_precedes_cached_open_v1'


def main():
    spec=importlib.util.spec_from_file_location('approved_deployer',STAGE/'deploy_successor_closed_projection_20261018.py')
    deployment=importlib.util.module_from_spec(spec);spec.loader.exec_module(deployment)
    deployment.guards();status=deployment.consumer()
    baseline=json.loads((STAGE/'deployment_v1.json').read_bytes())
    cmd=subprocess.check_output(['sudo','-n','docker','exec','ix-trading-v4-manager-1','cat','/proc/1099594/cmdline'],timeout=10)
    if cmd!=b'python3\x00-m\x00execution_layer_v4.successor_demo_consumer_v2\x00--root\x00/srv/ai-server/trading\x00':
        raise ValueError('same_actual_consumer_process_required')
    snapshots={}
    now=int(time.time()*1000)
    for name in ('lifecycle_reconcile.json','positions_state.json'):
        path=ROOT/'execution_layer_v4/runtime'/name
        if path.stat().st_size>16*1024**2:raise ValueError('snapshot_bound')
        data=json.loads(path.read_bytes())
        at=int(datetime.fromisoformat(data['updated_at']).timestamp()*1000)
        if (data.get('closed_owner_projection_contract')!=CONTRACT or at<baseline['deployed_at_ms']
            or not 0<=now-at<=120000):raise ValueError('fresh_normal_cycle_new_contract_not_yet_observed')
        positions=[]
        for row in data['positions']:
            protection=row.get('protection')or{}
            if row.get('position_open') and (row['state']!='PROTECTED_OPEN'
                    or protection.get('stop_count',0)<1 or protection.get('tp_count',0)<1):
                raise ValueError('existing_open_protection_requires_review')
            positions.append(dict(symbol=row['symbol'],state=row['state'],position_open=row['position_open'],
                candidate_id=(row.get('plan_snapshot')or{}).get('candidate_id'),
                stop_count=protection.get('stop_count'),tp_count=protection.get('tp_count')))
        snapshots[name]=dict(updated_at=data['updated_at'],contract=CONTRACT,
            publication_mode=data.get('publication_mode'),positions=positions,
            guard=data.get('stale_exchange_read_guard'),state_write_skipped=data.get('state_write_skipped'))
    if snapshots['lifecycle_reconcile.json']['positions']!=snapshots['positions_state.json']['positions']:
        raise ValueError('two_projection_reads_raced_retry_existing_files')
    if deployment.sha(deployment.LIVE)!=deployment.NEW:raise ValueError('installed_drift')
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),consumer=status,
        same_actual_consumer_pid=1099594,normal_manager_cycle_verified=True,snapshots=snapshots,
        installed_sha256=deployment.NEW,source_financial_pins_unchanged=True,
        natural_closed_owner_resolution_verified=False,
        natural_resolution_note='No new closed-owner pruning branch is claimed from current protected-open snapshot.',
        exchange_requests=0,order_writes=0,restarts=0,economic_cure_established=False)
    with (STAGE/'runtime_verification_v1.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof,sort_keys=True))


if __name__=='__main__':main()
