"""Archive frozen evidence and merge ops notes; never install trading code."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    pairs=[('successor_change_epochs_20261014_local_v1.json','successor_change_epochs_20261014_v1.json'),
        ('successor_day_cash_execution_20261014_local_v1.json','successor_day_cash_execution_20261014_v1.json'),
        ('successor_post_reload_source_analysis_20261014_local_v1.json','successor_post_reload_source_analysis_20261014_v1.json'),
        ('successor_entry_minute_bound_analysis_20261014_local_v1.json','successor_entry_minute_bound_analysis_20261014_v1.json')]
    for a,b in pairs:
        if json.loads((STAGE/a).read_bytes())!=json.loads((STAGE/b).read_bytes()):
            raise ValueError('full_parsed_parity:'+a)
    bound=json.loads((STAGE/pairs[-1][0]).read_bytes())
    inputs=dict(source='successor_post_reload_sources_20261014_v1.json',
        snapshot='successor_current_loss_delta_20261014T1740_v1.json',
        peaks='successor_day_owned_excursions_20261014_v1.json',
        marks='successor_post_reload_mark_bounds_20261014_v1.json')
    if any(sha(STAGE/n)!=bound['input_sha256'][k] for k,n in inputs.items()):raise ValueError('bound_input_hashes')
    if bound['measured']!=5 or bound['both_activation_paths_excluded_count']!=5:raise ValueError('five_gap_exclusions')
    if sha(STAGE/'tools/analyze_successor_entry_minute_bounds.py')!=bound['implementation_sha256']:raise ValueError('bound_code_hash')
    report='successor_day_epoch_and_peak_review_20261014.md'
    names=[report,*[n for pair in pairs for n in pair],*inputs.values(),
        'successor_active_epoch_rows_20261014_v2.json','successor_current_loss_delta_20261014_post_fee_v1.json',
        'profit_lock_fee_profile_live_proof_20261014_v1.json','commission_receive_window_live_proof_20261014_v2.json',
        *['tools/'+n+'.py' for n in ('capture_successor_post_reload_sources','collect_successor_post_reload_mark_bounds',
            'analyze_successor_entry_minute_bounds','test_successor_entry_minute_bounds','analyze_successor_joint_sources',
            'analyze_successor_eleven_sources','analyze_successor_change_epochs','test_successor_change_epochs',
            'test_successor_joint_sources','capture_successor_active_epoch_rows','run_successor_joint_cash_stage',
            'publish_successor_epoch_peak_review')]]
    hashes={n:sha(STAGE/n) for n in names}
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/epoch_peak_review_pack_v1'
    for n in names:immutable_copy(STAGE/n,pack/n)
    manifest=dict(files=hashes,full_parsed_parity_pairs=pairs,tests_each_host=13,
        live_changes=False,economic_cure=False,cohort_frozen_at='2026-10-14T17:37:37.183166+00:00')
    raw=json.dumps(manifest,sort_keys=True,indent=2)+'\n'
    path=pack/'manifest.json'
    if path.exists():
        if path.read_text()!=raw:raise ValueError('manifest_collision')
    else:
        with path.open('x') as f:f.write(raw)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                    ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['publish','--ops-only'];publish_docs()
    print('sealed='+str(pack))


def publish_whole_cohort(first_hour=False):
    pairs=[('successor_post_reload_opportunity_analysis_20261015_local_v1.json','successor_post_reload_opportunity_analysis_20261015_v1.json'),
        ('successor_post_reload_source_cohort_analysis_20261015_local_v1.json','successor_post_reload_source_cohort_analysis_20261015_v1.json')]
    if first_hour:
        pairs=[('successor_first_reload_hour_analysis_20261015_local_v1.json','successor_first_reload_hour_analysis_20261015_v1.json'),
            ('successor_first_reload_hour_source_analysis_20261015_local_v1.json','successor_first_reload_hour_source_analysis_20261015_v1.json')]
    for a,b in pairs:
        if json.loads((STAGE/a).read_bytes())!=json.loads((STAGE/b).read_bytes()):raise ValueError('full_parity:'+a)
    measured=json.loads((STAGE/pairs[-1][0]).read_bytes())
    if measured['groups']['ALL']['count']!=(33 if first_hour else 17) or measured['groups']['ALL']['actual_closed_net']!=('-3.51654585' if first_hour else '-4.85131305'):
        raise ValueError('whole_cohort_result')
    names=['successor_post_reload_opportunity_cohort_20261015_v1.json',
        'successor_post_reload_entry_prefixes_20261015_v1.json',
        'successor_post_reload_opportunity_index_20261015_v1.json',
        'successor_post_reload_opportunity_index_20261015_v1.sqlite3',
        'successor_post_reload_sources_20261014_v1.json',
        'successor_post_reload_whole_cohort_review_20261015.md',
        *[n for pair in pairs for n in pair],
        *['tools/'+n+'.py' for n in ('build_successor_opportunity_index','capture_successor_opportunity_cohort',
            'capture_successor_entry_stop_prefixes','analyze_successor_opportunity_cohort',
            'analyze_successor_post_reload_cohort','test_successor_post_reload_cohort',
            'test_successor_opportunity_index','test_successor_opportunity_cohort',
            'run_successor_joint_cash_stage','publish_successor_epoch_peak_review')]]
    if first_hour:
        names[:6]=['successor_first_reload_hour_cohort_20261015_v1.json',
            'successor_first_reload_hour_prefixes_20261015_v1.json',
            'successor_first_reload_hour_index_20261015_v1.json',
            'successor_first_reload_hour_index_20261015_v1.sqlite3',
            'commission_receive_window_live_proof_20261014_v2.json',
            'successor_first_reload_hour_review_20261015.md']
    index=json.loads((STAGE/names[2]).read_bytes())
    if index['expected_pairs']!=(6264 if first_hour else 1044) or index['missing_patterns'] or sha(STAGE/names[3])!=index['database_sha256']:
        raise ValueError('complete_cold_index_hash')
    if sha(STAGE/names[0])!=measured['input_sha256']['cohort'] or sha(STAGE/names[1])!=measured['input_sha256']['prefixes']:
        raise ValueError('measurement_inputs')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-15'/('first_reload_hour_pack_v1' if first_hour else 'post_reload_whole_cohort_pack_v1')
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    manifest=dict(files=hashes,full_parsed_parity_pairs=pairs,tests_each_host=(15 if first_hour else 13),
        live_changes=False,exchange_requests=0,economic_cure=False,
        full_outcome_independent_birth_cohort=False)
    raw=json.dumps(manifest,sort_keys=True,indent=2)+'\n';path=pack/'manifest.json'
    if path.exists():
        if path.read_text()!=raw:raise ValueError('manifest_collision')
    else:
        with path.open('x') as f:f.write(raw)
    report=names[5];immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                    ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['publish','--ops-only'];publish_docs()
    print('sealed='+str(pack))


if __name__=='__main__':
    if sys.argv[1:]==['--first-reload-hour']:publish_whole_cohort(first_hour=True)
    elif sys.argv[1:]==['--post-reload-cohort']:publish_whole_cohort()
    else:main()
