"""Pinned observation-only deployment; service activation is a separate guard."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import py_compile
import shutil
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
OLD='ec7e28353f0e5da8bc8b5a13d075337f0e5348de6f9abb819d4a0551828136e4'
NEW='47bafd47cfc86f61a43750522bc9987782a5afc035f758cf5650906e45abd338'


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    src=STAGE/'execution_layer_v4/successor_demo_consumer_v2.py'
    dst=ROOT/'execution_layer_v4/successor_demo_consumer_v2.py'
    if sha(src)!=NEW or sha(dst)!=OLD:raise ValueError('consumer_version_drift')
    names=['research_lab/cpc_successor_v1/entry_window_v2.py','research_lab/config/cpc_successor_entry_window_v2.json',
        'research_lab/config/cpc_successor_operator_limits_v2.json','execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json']
    pinned={n:sha(ROOT/n) for n in names}
    if pinned[names[0]]!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':raise ValueError('native_drift')
    py_compile.compile(str(src),doraise=True)
    backup=ROOT/'backups'/('successor_read_timing_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    shutil.copy2(dst,backup/'successor_demo_consumer_v2.py')
    pending=dst.with_name(dst.name+'.read_timing_pending')
    if pending.exists():raise ValueError('pending_file_collision')
    shutil.copy2(src,pending)
    if sha(pending)!=NEW:raise ValueError('copy_checksum')
    os.replace(pending,dst)
    py_compile.compile(str(dst),doraise=True)
    if sha(dst)!=NEW or any(sha(ROOT/n)!=v for n,v in pinned.items()):raise ValueError('post_deployment_drift')
    proof=dict(backup=str(backup),consumer_before=OLD,consumer_after=NEW,unchanged_files=pinned,
        observation_only=True,activation_verified=False,service_restarted=False,
        new_polling_services=0,risk_or_authority_changed=False)
    with (backup/'deployment.json').open('x',encoding='utf-8') as f:json.dump(proof,f,sort_keys=True,indent=2)
    with (STAGE/'successor_read_timing_deployment_20261013_v1.json').open('x',encoding='utf-8') as f:json.dump(proof,f,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
