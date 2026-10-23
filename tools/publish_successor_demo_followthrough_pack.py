"""Archive forensic close paths and merge docs, never mutate runtime code."""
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


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    source='successor_joint_original_sources_20261014_v1.json'
    capture='successor_demo_followthrough_inputs_20261014_v1.json'
    pair=['successor_demo_followthrough_20261014_local_v3.json','successor_demo_followthrough_20261014_v3.json']
    a,b=[json.loads((STAGE/n).read_bytes()) for n in pair]
    if a!=b or a['groups']['ALL']['count']!=43:raise ValueError('whole_output_parity')
    for name,key in ((source,'source_sha256'),(capture,'capture_sha256'),('tools/analyze_successor_demo_followthrough.py','implementation_sha256')):
        if sha(STAGE/name)!=a[key]:raise ValueError('artifact_pin')
    report='successor_demo_followthrough_review_20261014.md'
    names=[source,capture,*pair,report,*['tools/'+n+'.py' for n in (
        'capture_successor_demo_followthrough','analyze_successor_demo_followthrough',
        'test_successor_demo_followthrough','run_successor_joint_cash_stage','publish_successor_demo_followthrough_pack')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/demo_followthrough_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=json.dumps(dict(files=hashes,full_parsed_parity=True,new_tests_each_host=7,
        windows_combined_tests=15,live_changes=False,economic_cure=False),sort_keys=True,indent=2)+'\n'
    target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('x') as f:f.write(payload)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                    ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
