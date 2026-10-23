"""Current218 owned-bookkeeping packet only, no runtime or financial edits."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    pin='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native)!=pin:raise ValueError('native_drift')
    snapshot='successor_current_loss_delta_20261012T0248_v1.json';result='successor_fresh_closure_attribution_20261012_v2.json'
    if sha(STAGE/snapshot)!='fbde61241747abfbc9d8746003b4004ff822a8abd303ed6d5a33c27359f90116':raise ValueError('snapshot_pin')
    if sha(STAGE/result)!='f48ad647a3704171b6480ae915ee41a83f4b464aaaf25d99e563e642ad844c3e':raise ValueError('result_pin')
    r=json.loads((STAGE/result).read_bytes())
    if r['total_count']!=218 or r['fresh_count']!=6 or r['exchange_audited'] is not False:raise ValueError('scope')
    names=[snapshot,result,'successor_fresh_closure_review_20261012.md',
        'tools/analyze_successor_fresh_closure_attribution.py','tools/test_successor_fresh_closure_attribution.py',
        'tools/run_successor_fresh_closures_stage.py','tools/publish_successor_fresh_closures.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/fresh_closure_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=pin,economic_cure='OPEN',runtime_authority='NONE'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n,h in hashes.items():
        if sha(pack/n)!=h:raise ValueError('packet_verify')
    for n in (snapshot,result,'successor_fresh_closure_review_20261012.md'):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
