"""Seal benchmark evidence and ops notes only; not a source promotion."""
import gzip,hashlib,json,shutil,sys
from pathlib import Path
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parent='successor_matched_rule_controls_20261015_v2.json';extended='successor_matched_rule_controls_20261015_v3.json'
    pair=['successor_matched_rule_analysis_20261015_local_v2.json','successor_matched_rule_analysis_20261015_v2.json']
    a,b=[json.loads((STAGE/n).read_bytes()) for n in pair]
    if a!=b or a['source_selected']!=33 or a['matched_native']!=33:raise ValueError('complete_parsed_parity')
    raw=(STAGE/extended).read_bytes();source=json.loads(raw);old=json.loads((STAGE/parent).read_bytes())
    if hashlib.sha256(raw).hexdigest()!=a['input_sha256']:raise ValueError('analysis_input_hash')
    if gzip.decompress((STAGE/(extended+'.gz')).read_bytes())!=raw:raise ValueError('compressed_input_parity')
    if len(source['rows'])!=1027 or len(old['rows'])!=1027:raise ValueError('complete_arm_count')
    excluded={'future_bars','future_conflicting_clocks'}
    if any({k:v for k,v in x.items() if k not in excluded}!={k:v for k,v in y.items() if k not in excluded}
           for x,y in zip(old['rows'],source['rows'])):raise ValueError('original_decision_contract_changed')
    if {k:v for k,v in old.items() if k!='rows'}!={k:v for k,v in source.items() if k not in ('rows','outcome_extension')}:
        raise ValueError('original_matching_contract_changed')
    if source['outcome_extension']['parent_sha256']!=sha(STAGE/parent):raise ValueError('original_control_input_hash')
    for name,pin in [('capture_successor_matched_rule_controls',source['implementation_sha256']),
                     ('extend_successor_matched_control_paths',source['outcome_extension']['implementation_sha256']),
                     ('analyze_successor_matched_rule_controls',a['implementation_sha256'])]:
        if sha(STAGE/'tools'/(name+'.py'))!=pin:raise ValueError('execution_code_hash:'+name)
    report='successor_matched_rule_controls_review_20261015.md'
    names=[parent,extended,extended+'.gz',*pair,report,'successor_first_reload_hour_cohort_20261015_v1.json',
        'successor_first_reload_hour_index_20261015_v1.json',
        'successor_current_loss_delta_20261015_matched_followup_v1.json',
        'successor_matched_followup_cash_20261015_v1.json','successor_matched_followup_epochs_20261015_v1.json',
        *['tools/'+n+'.py' for n in ('capture_successor_matched_rule_controls','extend_successor_matched_control_paths',
            'analyze_successor_matched_rule_controls','test_successor_matched_rule_controls',
            'analyze_successor_signal_price_paths','analyze_successor_bracket_bounds','run_successor_joint_cash_stage',
            'capture_successor_short_cluster_sources','replay_successor_six_clock_price_owners',
            'capture_successor_current_loss_delta','analyze_successor_latest_cash_execution','analyze_successor_change_epochs',
            'publish_successor_matched_control_pack')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-15/matched_rule_control_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    manifest=dict(files=hashes,helper_tests_each_host=6,full_parsed_analysis_parity=True,
        full_original_source_and_matching_contract_preserved=True,only_outcome_path_extended=True,
        executable_control_strategy=False,statistical_holdout=False,economic_cure=False,live_changes=False,
        exchange_requests=0,cold_dependency_reference='preceding immutable price-owner and first-reload-hour packs')
    text=json.dumps(manifest,sort_keys=True,indent=2)+'\n';target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=text:raise ValueError('manifest_collision')
    else:
        with target.open('x') as f:f.write(text)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
