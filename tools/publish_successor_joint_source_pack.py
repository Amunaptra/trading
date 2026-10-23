"""Archive original-source research and merge documentation, no runtime deploy."""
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
    original='successor_joint_original_sources_20261014_v1.json'
    pair=['successor_joint_source_analysis_20261014_'+n+'_v1.json' for n in ('local','')]
    pair[1]='successor_joint_source_analysis_20261014_v1.json'
    a,b=[json.loads((STAGE/n).read_bytes()) for n in pair]
    if a!=b or a['measured']!=43 or sha(STAGE/original)!=a['source_sha256']:raise ValueError('full_parity_or_source')
    capture=json.loads((STAGE/original).read_bytes())
    if capture['matched']!=43 or capture['missing']:raise ValueError('incomplete_source')
    if sha(STAGE/'tools/analyze_successor_joint_sources.py')!=a['implementation_sha256']:raise ValueError('analysis_pin')
    if sha(STAGE/'tools/analyze_successor_eleven_sources.py')!=a['measurement_implementation_sha256']:raise ValueError('measurement_pin')
    report='successor_joint_source_review_20261014.md'
    names=[original,*pair,report,*['tools/'+n+'.py' for n in (
        'capture_successor_joint_sources','analyze_successor_joint_sources','test_successor_joint_sources',
        'run_successor_joint_cash_stage','publish_successor_joint_source_pack',
        'capture_successor_eleven_sources','capture_successor_short_cluster_sources',
        'analyze_successor_eleven_sources','analyze_successor_native_source_shape','analyze_successor_impulse_origin')],
        *['research_lab/cpc_successor_v1/'+n+'.py' for n in ('impulse_origin_v3','entry_displacement_v3')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/joint_source_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=json.dumps(dict(files=hashes,full_parsed_parity=True,new_tests_each_host=4,
        windows_combined_source_tests=10,live_changes=False,economic_cure=False),sort_keys=True,indent=2)+'\n'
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
