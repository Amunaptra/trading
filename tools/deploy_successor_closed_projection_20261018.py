"""Explicitly approved one-file deployment; no exchange API or process restart."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import tempfile
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_closed_projection_deploy_20261018')
LIVE=ROOT/'execution_layer_v4/lifecycle_reconcile_once.py'
OLD='3c0d0c6ee80690cf9977768b8585279c9b86fc07bbea76631372b685df2ff428'
NEW='13d6868b4ac7202000470d6816205ef849c5c4c8fc2f6007221d27abfcf9126a'
PINS={
 'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
 'execution_layer_v4/src/successor_demo_binding_v2.py':'1a62403a1305a457410c5877b43c74f1f6671a44f07357ff560a33a4a644f176',
 'execution_layer_v4/src/successor_reservations_v2.py':'25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15',
 'execution_layer_v4/src/successor_dispatch_v2.py':'fe2cb84bd79b4fcb53ebf3d50ee20b84a1994e3053c8f897893c990808efb960',
 'execution_layer_v4/successor_demo_gateway_v2.py':'1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40',
 'execution_layer_v4/src/successor_demo_quotes_v2.py':'71ccb321f49ef04fbac87a8f2a1938c685b00ecdf0555c60e581fc840d593cd9',
 'execution_layer_v4/config/settings.json':'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
 'execution_layer_v4/config/successor_demo_activation_v2.json':'450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a',
 'execution_layer_v4/config/successor_evaluation_v2.json':'59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d',
}


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def deny(*args,**kwargs):raise AssertionError('network_forbidden_in_deployer')


def guards():
    for name,pin in PINS.items():
        if sha(ROOT/name)!=pin:raise ValueError('source_financial_drift:'+name)


def consumer():
    path=ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json'
    if path.stat().st_size>1024**2:raise ValueError('status_bound')
    data=json.loads(path.read_bytes());age=int(time.time()*1000)-data['generated_at_ms']
    if not 0<=age<=10000 or data['state']!='ACTIVE_DEMO' or data['orders_enabled'] is not True:
        raise ValueError('fresh_active_consumer_required')
    if data['counters']['started_at_ms']!=1792235805417:raise ValueError('consumer_epoch_changed')
    return dict(state=data['state'],orders_enabled=True,age_ms=age,
                epoch=data['counters']['started_at_ms'],active=data['active_reservations'])


def main():
    socket.socket.connect=deny;socket.socket.connect_ex=deny;socket.create_connection=deny
    output=STAGE/'deployment_v1.json'
    if output.exists():raise ValueError('one_shot_deployment_only')
    staged=STAGE/'lifecycle_reconcile_once.py'
    if ROOT.resolve()!=ROOT or LIVE.is_symlink() or staged.is_symlink():raise ValueError('explicit_targets_required')
    guards();before=consumer()
    if sha(LIVE)!=OLD or sha(staged)!=NEW:raise ValueError('exact_tested_versions_required')
    compile(staged.read_bytes(),str(LIVE),'exec')
    backup=ROOT/'backups'/('successor_closed_projection_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(exist_ok=False)
    saved=backup/'execution_layer_v4/lifecycle_reconcile_once.py';saved.parent.mkdir()
    shutil.copy2(LIVE,saved)
    if sha(saved)!=OLD:raise ValueError('backup_hash')
    properties=LIVE.stat();descriptor,name=tempfile.mkstemp(prefix='.closed_projection_',suffix='.py',dir=LIVE.parent)
    temporary=Path(name)
    published=False
    try:
        with os.fdopen(descriptor,'wb') as stream:
            stream.write(staged.read_bytes());stream.flush();os.fsync(stream.fileno())
        shutil.copystat(LIVE,temporary)
        os.chown(temporary,properties.st_uid,properties.st_gid)
        guards()
        if sha(LIVE)!=OLD or sha(temporary)!=NEW:raise ValueError('publication_drift')
        os.replace(temporary,LIVE);published=True
        fd=os.open(LIVE.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
        compile(LIVE.read_bytes(),str(LIVE),'exec')
        guards();after=consumer()
        if sha(LIVE)!=NEW:raise ValueError('installed_hash')
    finally:
        if temporary.exists():temporary.unlink()  # only our unpublished explicit temporary file
    proof=dict(deployed_at=datetime.now(timezone.utc).isoformat(),deployed_at_ms=int(time.time()*1000),
        host='192.168.100.197',changed_file=str(LIVE),backup=str(backup),backup_file=str(saved),
        previous_sha256=OLD,installed_sha256=NEW,source_financial_pins=PINS,
        pins_unchanged=True,syntax_verified=True,normal_manager_reload_required=True,
        runtime_execution_verified=False,natural_closed_owner_resolution_verified=False,
        consumer_before=before,consumer_after=after,explicit_human_approval=True,
        exchange_requests=0,order_writes=0,config_changes=0,restarts=0,economic_cure_established=False)
    with output.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    with (backup/'deployment_manifest.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof,sort_keys=True))


if __name__=='__main__':main()
