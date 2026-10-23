"""Seal diagnostic only; financial Consumer is never copied into live root."""
import hashlib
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
    consumer=ROOT/'execution_layer_v4/successor_demo_consumer_v2.py'
    expected='ec7e28353f0e5da8bc8b5a13d075337f0e5348de6f9abb819d4a0551828136e4'
    if sha(consumer)!=expected:raise ValueError('consumer_drift')
    name='successor_ready_read_scheduling_probe_20261013_v1.json'
    proof=json.loads((STAGE/name).read_bytes())
    if proof['consumer_sha256']!=expected or proof['test_sha256']!=sha(STAGE/'tools/test_successor_ready_read_scheduling.py'):
        raise ValueError('tested_version_drift')
    if proof['live_failure_attribution_proved'] or proof['financial_changes'] or proof['runtime_authority']!='NONE':
        raise ValueError('diagnostic_boundary')
    cases=proof['cases']
    if [c['total_entry_sends'] for c in cases]!=[2,1] or not all(c['first_fill_protection_drained'] and c['synthetic_clock'] for c in cases):
        raise ValueError('required_cases')
    review='successor_ready_read_scheduling_review_20261013.md'
    names=[name,review,'tools/test_successor_ready_read_scheduling.py','tools/run_successor_ready_read_probe.py',
        'tools/publish_successor_ready_read_probe.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/ready_read_probe_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    body=(json.dumps(dict(files=hashes,consumer_sha256=expected,runtime_authority='NONE',economic_cure='OPEN',
        financial_changes=0,live_failure_attribution_proved=False),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=body:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as f:f.write(body)
    for n in (name,review):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
