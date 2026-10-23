"""Observation-only feed deployment; V4/Collector/financial policy untouched."""
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
BASE='research_lab/cpc_successor_v1/'
OLD={'public_5m_feed_v2.py':'05e80004e7b9f074f939a65d7486bd4bd0a771828b18357259b44e213284f63a',
     'entry_admission_v2.py':'7436fa0ede9797145c870e6b72c22a244e3812ef06fd38cf4d26e0cacc80e4e0',
     'bar_volume_v3.py':'8a05179f3d3780e1a693eeb42bf0d9fb9ac07a48a4ef3085355b513d184126d8',
     'run_coverage_feed_v2.py':'4aa4f6fe4ce756e9d94ffd7c75456985e98c88e6caa356587cc8aa9a70b1713a'}
NEW=('aggressor_flow_v1.py','aggressor_flow_observations_v2.py')
CONTAINER='ix-trading-entry-v2-feed-1'
GUARDS=[BASE+'entry_window_v2.py','research_lab/config/cpc_successor_entry_window_v2.json',
        'research_lab/config/cpc_successor_market_scheduler_full_universe.json',
        'execution_layer_v4/config/settings.json']


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    local=json.loads((STAGE/'successor_flow_owner_local_proof_20261012_v2.json').read_bytes())
    nas=json.loads((STAGE/'successor_flow_owner_nas_proof_20261012_v2.json').read_bytes())
    if local['tests']!=108 or nas['tests']!=108 or local['failures'] or nas['failures']:
        raise ValueError('full_regression_required')
    if local['candidate_hashes']!=nas['candidate_hashes']:raise ValueError('candidate_parity')
    files=list(OLD)+list(NEW)
    for name in files:
        if sha(STAGE/BASE/name)!=nas['candidate_hashes'][name]:raise ValueError('candidate_drift')
        compile((STAGE/BASE/name).read_bytes(),name,'exec')
    for name,pin in OLD.items():
        if sha(ROOT/BASE/name)!=pin:raise ValueError('live_drift:'+name)
    for name in NEW:
        if (ROOT/BASE/name).exists():raise ValueError('unexpected_existing_module:'+name)
    guard={name:sha(ROOT/name) for name in GUARDS}
    if guard[GUARDS[0]]!=nas['native_sha256'] or guard[GUARDS[0]]!=local['native_sha256']:
        raise ValueError('financial_source_drift')
    phase=int(time.time()*1000)%300000
    if phase<20000 or phase>280000:raise ValueError('defer_feed_restart_around_candle_boundary')
    backup=ROOT/'backups'/('successor_flow_owner_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir();print('backup='+str(backup),flush=True)
    for name in OLD:
        dest=backup/BASE/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/BASE/name,dest)
    before=json.loads(subprocess.check_output(['docker','inspect','--format','{{json .State}}',CONTAINER]))
    state=dict(backup=str(backup),guard_hashes=guard,original_hashes=OLD,originally_absent=list(NEW),
        before_started_at=before['StartedAt'],candidate_hashes=nas['candidate_hashes'],financial_policy_changed=False)
    (backup/'deployment_before.json').write_text(json.dumps(state,sort_keys=True,indent=2))
    installed=[]
    try:
        for name in files:
            target=ROOT/BASE/name;pending=target.with_name(target.name+'.flow-pending')
            shutil.copyfile(STAGE/BASE/name,pending);os.chmod(pending,0o644);pending.replace(target);installed.append(name)
        for name in files:
            if sha(ROOT/BASE/name)!=nas['candidate_hashes'][name]:raise ValueError('copy_mismatch')
        if any(sha(ROOT/name)!=pin for name,pin in guard.items()):raise ValueError('guard_changed')
        subprocess.run(['docker','restart','--time','20',CONTAINER],check=True,timeout=35)
        after=json.loads(subprocess.check_output(['docker','inspect','--format','{{json .State}}',CONTAINER]))
        if not after['Running'] or after['StartedAt']==before['StartedAt']:raise ValueError('restart_not_running')
        state.update(after_started_at=after['StartedAt'],running=True,live_data_proof_pending=True,
                     only_restarted_container=CONTAINER)
        (backup/'deployment_after.json').write_text(json.dumps(state,sort_keys=True,indent=2))
        print(json.dumps(state),flush=True)
    except Exception:
        for name in installed:
            target=ROOT/BASE/name
            if name in OLD:shutil.copy2(backup/BASE/name,target)
            elif target.is_file():target.unlink()  # Only these exact newly installed research modules.
        subprocess.run(['docker','restart','--time','20',CONTAINER],check=True,timeout=35)
        raise


if __name__=='__main__':main()
