"""Seal financial-component research only; no live source/stop changes."""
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
    pair=['successor_stop_anchor_pair_20261014_local_v1.json','successor_stop_anchor_pair_20261014_v1.json']
    a,b=[json.loads((STAGE/n).read_bytes()) for n in pair]
    if a!=b or a['source_count']!=111 or a['groups']['ALL']['measurable_owner_stops']!=95 or a['integrity_failures']:
        raise ValueError('full_pair_parity')
    inputs=dict(cohort='successor_opportunity_cohort_20261014_v1.json',prefixes='successor_entry_stop_prefixes_20261014_v1.json')
    if any(file_sha(STAGE/n)!=a['input_sha256'][k] for k,n in inputs.items()):raise ValueError('input_pin')
    if file_sha(STAGE/'tools/analyze_successor_stop_anchor_pair.py')!=a['implementation_sha256']:raise ValueError('analysis_pin')
    report='successor_stop_anchor_pair_review_20261014.md'
    names=[*pair,*inputs.values(),report,*['tools/'+n+'.py' for n in ('capture_successor_entry_stop_prefixes',
        'analyze_successor_stop_anchor_pair','test_successor_stop_anchor_pair','run_successor_joint_cash_stage',
        'publish_successor_stop_anchor_pack','analyze_successor_signal_price_paths','replay_successor_six_clock_price_owners')],
        *['research_lab/cpc_successor_v1/'+n+'.py' for n in ('price_hierarchy_owner_v3','price_owned_entry_planner_v3',
            'setup_hierarchy_v3','impulse_origin_v3','setup_lifecycle_v3')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/stop_anchor_pair_pack_v1'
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
