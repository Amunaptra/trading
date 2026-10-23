"""Seal diagnostic evidence only; financial source and service state untouched."""
import json
from pathlib import Path
import shutil
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

def main():
    native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!=native:raise ValueError('native_drift')
    packet='successor_fresh_price_response_20261013_v1.json'
    local='successor_fresh_price_response_proof_20261013_v1.json'
    nas='successor_fresh_price_response_proof_20261013_nas_v1.json'
    p=json.loads((STAGE/local).read_bytes());n=json.loads((STAGE/nas).read_bytes())
    if p!=n or not p['all30_price_response_replayed_exact'] or not p['all10_cash_source_clock_geometry_verified']:
        raise ValueError('replay_proof')
    if sha(STAGE/packet)!='614169f7e399debbf2a074e3abeaf369fcf89746b296db419ca09b74fe320396':
        raise ValueError('packet_pin')
    for key,name in [('packet',packet),('source','successor_fresh_flow_closures_20261013_v1.json'),
                     ('snapshot','successor_current_loss_delta_20261013T0044_v1.json')]:
        if p['input_hashes'][key]!=sha(STAGE/name):raise ValueError('input_proof_pin')
    names=[packet,local,nas,'successor_fresh_price_response_review_20261013.md',
        'successor_fresh_flow_closures_20261013_v1.json','successor_current_loss_delta_20261013T0044_v1.json',
        *['tools/'+name for name in ('analyze_successor_fresh_price_response.py',
        'capture_successor_fresh_price_response.py','test_successor_fresh_price_response.py',
        'verify_successor_fresh_price_response.py','run_successor_fresh_price_response_stage.py',
        'publish_successor_fresh_price_response.py')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/fresh_price_response_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,economic_cure='OPEN',runtime_authority='NONE'),
                        sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names[:4]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

if __name__=='__main__':main()
