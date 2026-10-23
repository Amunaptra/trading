"""Seal causal breadth research only, preserve live code and unrelated docs."""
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
from tools.capture_successor_opportunity_cohort import file_sha


def main():
    pair=['successor_causal_breadth_analysis_20261014_local_v1.json','successor_causal_breadth_analysis_20261014_v1.json']
    a,b=[json.loads((STAGE/n).read_bytes()) for n in pair]
    if a!=b or a['groups']['ALL']['count']!=111:raise ValueError('full_parity')
    names_by_key=dict(cohort='successor_opportunity_cohort_20261014_v1.json',
        capture='successor_causal_breadth_inputs_20261014_v1.json',paths='successor_opportunity_analysis_20261014_local_v2.json')
    if any(file_sha(STAGE/n)!=a['input_sha256'][k] for k,n in names_by_key.items()):raise ValueError('input_pin')
    if file_sha(STAGE/'tools/analyze_successor_causal_breadth.py')!=a['implementation_sha256']:raise ValueError('analysis_pin')
    report='successor_causal_market_breadth_review_20261014.md'
    names=[*pair,*names_by_key.values(),report,*['tools/'+n+'.py' for n in ('capture_successor_causal_breadth',
        'analyze_successor_causal_breadth','test_successor_causal_breadth','analyze_successor_short_cluster',
        'run_successor_joint_cash_stage','publish_successor_causal_breadth_pack')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/causal_breadth_pack_v1'
    hashes={n:file_sha(STAGE/n) for n in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=json.dumps(dict(files=hashes,full_parsed_parity=True,new_tests_each_host=6,
        live_changes=False,economic_cure=False),sort_keys=True,indent=2)+'\n'
    target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('x') as f:f.write(payload)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
