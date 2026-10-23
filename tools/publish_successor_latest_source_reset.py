"""Seal cold actual-source forensics; ops merge only, no financial promotion."""
import json
from pathlib import Path
import shutil
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
import research_lab.cpc_successor_v1
research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),
                                     *research_lab.cpc_successor_v1.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def main():
    native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py') != native:
        raise ValueError('live_native_drift')
    proof_name='successor_latest_source_reset_proof_20261013_v1.json'
    proof=json.loads((STAGE/proof_name).read_bytes())
    if not proof['all_parsed_platform_fields_exact'] or proof['clock_tests'] != 4 or proof['actual_scope'] != 9:
        raise ValueError('full_proof_required')
    names=list(proof['result_hashes'])+[proof_name,'successor_latest_source_reset_review_20261013.md']
    from tools.analyze_successor_latest_source_reset import FILES
    for key,name in FILES.items():
        if sha(STAGE/name) != proof['input_hashes'][key]:raise ValueError('input_changed')
        names.append(name)
    for name,digest in proof['result_hashes'].items():
        if sha(STAGE/name) != digest:raise ValueError('result_changed')
    names += ['tools/'+name for name in ('analyze_successor_latest_source_reset.py',
        'capture_successor_one_decision_trace.py','audit_successor_one_first_leg_decision.py',
        'run_successor_latest_source_reset_stage.py','test_successor_latest_source_reset.py',
        'verify_successor_latest_source_reset.py','publish_successor_latest_source_reset.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/latest_source_reset_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,runtime_authority='NONE',
        economic_cure='OPEN',financial_changes=0),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('immutable_manifest_collision')
    else:
        with target.open('xb') as stream:stream.write(payload)
    for name in names[:4]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
