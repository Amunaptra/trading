"""Seal cold opportunity index/cohort and merge research notes only."""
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
from tools.capture_successor_opportunity_cohort import file_sha


def main():
    manifest_name='successor_opportunity_index_20261014_v1.json'
    index=json.loads((STAGE/manifest_name).read_bytes())
    database=Path(index['database']);database_name=database.name
    if database.parent!=STAGE or file_sha(database)!=index['database_sha256'] or index['missing_patterns']:
        raise ValueError('cold_index_pin_or_population')
    cohort='successor_opportunity_cohort_20261014_v1.json'
    pair=['successor_opportunity_analysis_20261014_local_v2.json','successor_opportunity_analysis_20261014_v2.json']
    a,b=[json.loads((STAGE/n).read_bytes()) for n in pair]
    if a!=b or a['groups']['ALL']['count']!=111 or a['groups']['ALL']['actual_closed_count']!=44:
        raise ValueError('full_parity_or_population')
    if file_sha(STAGE/cohort)!=a['source_sha256'] or file_sha(STAGE/'tools/analyze_successor_opportunity_cohort.py')!=a['implementation_sha256']:
        raise ValueError('analysis_pin')
    capture=json.loads((STAGE/cohort).read_bytes())
    if capture['index_manifest_sha256']!=file_sha(STAGE/manifest_name):raise ValueError('index_manifest_pin')
    report='successor_opportunity_selection_review_20261014.md'
    names=[manifest_name,database_name,cohort,*pair,report,*['tools/'+n+'.py' for n in (
        'build_successor_opportunity_index','capture_successor_opportunity_cohort','analyze_successor_opportunity_cohort',
        'test_successor_opportunity_index','test_successor_opportunity_cohort','run_successor_joint_cash_stage',
        'publish_successor_opportunity_pack','analyze_successor_signal_price_paths','analyze_successor_latest_cash_execution',
        'capture_successor_short_cluster_sources','capture_successor_same_clock_controls')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/opportunity_cohort_pack_v1'
    hashes={n:file_sha(STAGE/n) for n in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=json.dumps(dict(files=hashes,full_parsed_parity=True,new_tests_each_host=7,windows_pricepath_combined=11,
        index_database_relative_path=database_name,live_changes=False,economic_cure=False),sort_keys=True,indent=2)+'\n'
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
