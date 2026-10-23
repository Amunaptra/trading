"""Seal read-only research and merge its documentation; never deploy code."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    local=STAGE/'successor_joint_cash_contract_20261014_local_v1.json'
    remote=STAGE/'successor_joint_cash_contract_20261014_v1.json'
    a=json.loads(local.read_bytes());b=json.loads(remote.read_bytes())
    if a!=b:raise ValueError('full_parsed_parity')
    if len(a['rows'])!=43 or a['groups']['stop']['count']!=24:raise ValueError('frozen_population')
    for name,pin in a['inputs'].items():
        if sha(STAGE/name)!=pin:raise ValueError('input_pin')
    if sha(STAGE/'tools/analyze_successor_joint_cash_contract.py')!=a['implementation_sha256']:
        raise ValueError('analysis_implementation_pin')
    live=ROOT/'execution_layer_v4/profit_lock_mirror_once.py'
    if sha(live)!='3f14b9e0de1a553aa39cfc5df9af08374d19440beffc0ffdc92191ec922cad01':
        raise ValueError('live_manager_drift')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/joint_cash_contract_pack_v1'
    names=[local.name,remote.name,*a['inputs'],
        'successor_joint_cash_contract_review_20261014.md',
        *['tools/'+n+'.py' for n in ('analyze_successor_joint_cash_contract','test_successor_joint_cash_contract',
            'test_probe_successor_exit_unit_contract','run_successor_joint_cash_stage','publish_successor_joint_cash_pack')]]
    hashes={n:sha(STAGE/n) for n in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    manifest=json.dumps(dict(files=hashes,whole_parsed_parity=True,tests_new_each_host=4,
        tests_windows_combined=32,live_changes=False,economic_cure=False),sort_keys=True,indent=2)+'\n'
    target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=manifest:raise ValueError('immutable_manifest_collision')
    else:
        with target.open('x') as f:f.write(manifest)
    report=names[4]
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                    ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['publish','--ops-only'];publish_docs()
    print('sealed='+str(pack))


if __name__=='__main__':main()
