"""Immutable read-only follow-up evidence; no financial/runtime deployment."""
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

def publish_entry_roles():
    names=['successor_six_clock_context_joined_replay_20261014_local_v1.json','successor_six_clock_context_joined_replay_20261014_v1.json',
        'successor_six_clock_role_corrected_replay_20261014_local_v1.json','successor_six_clock_role_corrected_replay_20261014_v1.json',
        'successor_owned_price_structure_20261014_local_v1.json','successor_owned_price_structure_20261014_v1.json',
        'successor_six_clock_role_price_paths_20261014_local_v1.json','successor_six_clock_role_price_paths_20261014_v1.json',
        'successor_price_entry_roles_and_paths_20261014.md','price_owned_entry_planner_v31_context_joined.py']
    for a,b in ((0,1),(2,3),(4,5)):
        if json.loads((STAGE/names[a]).read_bytes())!=json.loads((STAGE/names[b]).read_bytes()):raise ValueError('whole_role_evidence_parity')
    paths=[json.loads((STAGE/names[i]).read_bytes()) for i in (6,7)]
    if any(paths[0][k]!=paths[1][k] for k in paths[0] if k!='replay_sha256'):raise ValueError('path_semantic_parity')
    result=json.loads((STAGE/names[3]).read_bytes())
    if result['integrity_failures'] or result['side_arms']!=6264 or result['economic_validation']:
        raise ValueError('whole_role_scope')
    parent=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/whole_price_owner_pack_v1'
    links={'price_inputs':parent/'successor_six_clock_all_price_inputs_20261014_v1.json',
        'original_context_index':parent/'successor_six_clock_original_contexts_20261014_v2.json'}
    if result['source_sha256']!=sha(links['price_inputs']) or result['contexts_sha256']!=sha(links['original_context_index']):
        raise ValueError('linked_parent_hash')
    names+=['research_lab/config/cpc_successor_price_entry_role_contract_v3.json',
        'research_lab/config/cpc_successor_price_owned_trigger_isolation_v3.json']
    if result['policy_sha256']!=sha(STAGE/names[-2]):raise ValueError('role_policy_hash')
    names+=['tools/'+n for n in ('successor_original_context_index.py','replay_successor_six_clock_price_owners.py',
        'inspect_successor_owned_price_structure.py','analyze_successor_signal_price_paths.py','test_successor_signal_price_paths.py',
        'test_successor_original_context_index.py','test_successor_six_clock_price_replay.py','test_successor_price_owned_entry_planner.py',
        'test_successor_price_owned_comparison.py','analyze_successor_price_owned_comparison.py','test_successor_price_reference_store.py',
        'test_successor_price_hierarchy_owner.py','test_successor_entry_window_contract_v3.py','run_successor_latest_cash_stage.py',
        'publish_successor_ready_cash_followup.py')]
    names+=['research_lab/cpc_successor_v1/'+n for n in ('price_owned_entry_planner_v3.py','price_owner_reference_store_v3.py',
        'price_hierarchy_owner_v3.py','setup_hierarchy_v3.py','setup_lifecycle_v3.py','formation_motif_v3.py',
        'impulse_origin_v3.py','entry_window_contract_v3.py','entry_displacement_v3.py')]
    for path,expected in [('research_lab/cpc_successor_v1/entry_window_v2.py','c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'),
            ('execution_layer_v4/successor_demo_consumer_v2.py','7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a'),
            ('execution_layer_v4/src/successor_batch_v2.py','0af5d73670c3ea0ac2187ed2b2434896a3a3ebf1350007ff009001fe59504fb8')]:
        if sha(ROOT/path)!=expected:raise ValueError('live_drift:'+path)
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/price_entry_roles_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,linked_inputs={k:dict(path=str(v),sha256=sha(v)) for k,v in links.items()},
        tests_each_host=67,economic_cure='OPEN',financial_changes=0,source_entry_admission_installed=False,
        actual_execution_management_backtest=False),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    immutable_copy(pack/names[8],ROOT/'research_lab/reports'/names[8])
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

def publish_whole_price():
    names=['successor_six_clock_all_price_inputs_20261014_v1.json',
        'successor_six_clock_price_owner_replay_20261014_local_v2.json','successor_six_clock_price_owner_replay_20261014_v2.json',
        'successor_six_clock_original_contexts_20261014_v1.json','successor_six_clock_price_owner_review_20261014.md']
    result=json.loads((STAGE/names[1]).read_bytes())
    if result!=json.loads((STAGE/names[2]).read_bytes()):raise ValueError('whole_price_replay_parity')
    if (result['pattern_pairs']!=3132 or result['side_arms']!=6264 or result['integrity_failures']
            or result['source_sha256']!=sha(STAGE/names[0]) or result['economic_validation']):
        raise ValueError('whole_price_scope')
    contexts=json.loads((STAGE/names[3]).read_bytes())
    if contexts['context_pairs_found']!=1548 or contexts['duplicate_context_variants']:
        raise ValueError('context_capture_scope')
    broader='successor_six_clock_original_contexts_20261014_v2.json'
    index=json.loads((STAGE/broader).read_bytes())
    if (index['all_captured_context_pairs']!=2064 or index['duplicate_context_variants']
            or not index['all_visible_contexts_indexed']):raise ValueError('broad_context_index_scope')
    names+=[broader]
    names+=['research_lab/config/cpc_successor_price_owned_trigger_isolation_v3.json']
    if result['policy_sha256']!=sha(STAGE/names[-1]):raise ValueError('policy_hash')
    names+=['tools/'+n for n in ('replay_successor_six_clock_price_owners.py','test_successor_six_clock_price_replay.py',
        'capture_successor_six_clock_price_inputs.py','capture_successor_six_clock_contexts.py',
        'test_successor_price_owned_entry_planner.py','test_successor_price_owned_comparison.py',
        'analyze_successor_price_owned_comparison.py','test_successor_price_reference_store.py',
        'test_successor_price_hierarchy_owner.py','test_successor_entry_window_contract_v3.py',
        'run_successor_latest_cash_stage.py','publish_successor_ready_cash_followup.py')]
    names+=['research_lab/cpc_successor_v1/'+n for n in ('price_owned_entry_planner_v3.py','price_owner_reference_store_v3.py',
        'price_hierarchy_owner_v3.py','setup_hierarchy_v3.py','setup_lifecycle_v3.py','formation_motif_v3.py',
        'impulse_origin_v3.py','entry_window_contract_v3.py','entry_displacement_v3.py')]
    for path,expected in [('research_lab/cpc_successor_v1/entry_window_v2.py','c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'),
            ('execution_layer_v4/successor_demo_consumer_v2.py','7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a'),
            ('execution_layer_v4/src/successor_batch_v2.py','0af5d73670c3ea0ac2187ed2b2434896a3a3ebf1350007ff009001fe59504fb8')]:
        if sha(ROOT/path)!=expected:raise ValueError('runtime_drift:'+path)
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/whole_price_owner_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,tests_each_host=55,economic_cure='OPEN',source_entry_admission_installed=False,
        financial_changes=0,full_original_context_join_completed=False),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n in (names[2],names[4]):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

def publish_price_planner(isolation=False):
    names=['successor_delayed_native_trace_20261013_v1.json',
        'successor_price_owned_planner_probe_20261014_local_v2.json','successor_price_owned_planner_probe_20261014_v2.json',
        'successor_price_owned_comparison_20261014_local_v1.json','successor_price_owned_comparison_20261014_v1.json',
        'successor_price_owned_planner_review_20261014.md']
    if isolation:
        names=['successor_delayed_native_trace_20261013_v1.json',
            'successor_price_owned_trigger_isolation_20261014_local_v1.json','successor_price_owned_trigger_isolation_20261014_v1.json',
            'successor_price_owned_trigger_isolation_comparison_20261014_local_v1.json',
            'successor_price_owned_trigger_isolation_comparison_20261014_v1.json',
            'successor_price_owned_trigger_isolation_review_20261014.md']
    probe=json.loads((STAGE/names[1]).read_bytes())
    if probe!=json.loads((STAGE/names[2]).read_bytes()) or probe['decisions']!=34:
        raise ValueError('whole_planner_probe_parity')
    a=json.loads((STAGE/names[3]).read_bytes());b=json.loads((STAGE/names[4]).read_bytes())
    if {k:v for k,v in a.items() if k!='inputs_sha256'}!={k:v for k,v in b.items() if k!='inputs_sha256'}:
        raise ValueError('comparison_decision_parity')
    for result,probe_name in ((a,names[1]),(b,names[2])):
        if (result['selected_actual_sources']!=5 or result['economic_validation']
                or result['inputs_sha256']['source']!=sha(STAGE/names[0])
                or result['inputs_sha256']['probe']!=sha(STAGE/probe_name)):
            raise ValueError('comparison_parent_or_scope')
    policy='research_lab/config/'+('cpc_successor_price_owned_trigger_isolation_v3.json' if isolation else 'cpc_successor_price_owned_research_v3.json')
    if probe['research_policy_sha256']!=sha(STAGE/policy):raise ValueError('policy_parent')
    if (sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
            or sha(ROOT/'execution_layer_v4/successor_demo_consumer_v2.py')!='7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a'
            or sha(ROOT/'execution_layer_v4/src/successor_batch_v2.py')!='0af5d73670c3ea0ac2187ed2b2434896a3a3ebf1350007ff009001fe59504fb8'):
        raise ValueError('runtime_drift')
    names+=[policy]
    if isolation:
        cohort='successor_six_clock_all_price_inputs_20261014_v1.json'
        capture=json.loads((STAGE/cohort).read_bytes())
        if (capture['matched_pairs']!=3132 or capture['missing_pairs'] or capture['archives_present']!=3132
                or capture['financial_writes'] or capture['exchange_requests']
                or not all(r['stop_matches_original'] for r in b['rows'])):
            raise ValueError('whole_capture_or_stop_isolation')
        names+=[cohort,'tools/capture_successor_six_clock_price_inputs.py']
    names+=['tools/'+n for n in ('probe_successor_price_reference_trace.py','analyze_successor_price_owned_comparison.py',
        'test_successor_price_owned_entry_planner.py','test_successor_price_owned_comparison.py',
        'test_successor_price_reference_store.py','test_successor_price_hierarchy_owner.py',
        'test_successor_entry_window_contract_v3.py','analyze_successor_delayed_native_trace.py',
        'run_successor_latest_cash_stage.py','publish_successor_ready_cash_followup.py')]
    names+=['research_lab/cpc_successor_v1/'+n for n in ('price_owned_entry_planner_v3.py','price_owner_reference_store_v3.py',
        'price_hierarchy_owner_v3.py','setup_hierarchy_v3.py','setup_lifecycle_v3.py','formation_motif_v3.py',
        'impulse_origin_v3.py','entry_window_contract_v3.py','entry_displacement_v3.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14'/('price_trigger_isolation_pack_v1' if isolation else 'price_owned_planner_pack_v1')
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,economic_cure='OPEN',planner_deployed=False,
        source_entry_admission_installed=False,financial_changes=0,tests_each_host=49 if isolation else 47,
        full_opportunity_cohort=False,raw_platform_comparison_hashes_differ=True),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n in names[1:6]:immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

def publish_price_adapter():
    names=['successor_price_reference_adapter_probe_20261013_v1.json',
        'successor_price_reference_adapter_probe_20261013_local_v1.json','successor_delayed_native_trace_20261013_v1.json',
        'successor_price_reference_adapter_review_20261013.md']
    result=json.loads((STAGE/names[0]).read_bytes())
    if result!=json.loads((STAGE/names[1]).read_bytes()) or result['decisions']!=34:
        raise ValueError('whole_adapter_probe_parity')
    if result['source_sha256']!=sha(STAGE/names[2]) or not result['all_context_refresh_price_states_equal'] or not result['all_restart_states_equal']:
        raise ValueError('adapter_invariants')
    if not result['temporary_sqlite_only'] or result['price_owned_entry_policy_installed']:raise ValueError('cold_scope')
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':
        raise ValueError('live_native_drift')
    names+=['tools/'+n for n in ('probe_successor_price_reference_trace.py','test_successor_price_reference_store.py',
        'test_successor_price_hierarchy_owner.py','test_successor_entry_window_contract_v3.py',
        'analyze_successor_delayed_native_trace.py','run_successor_latest_cash_stage.py','publish_successor_ready_cash_followup.py')]
    names+=['research_lab/cpc_successor_v1/'+n for n in ('price_owner_reference_store_v3.py','price_hierarchy_owner_v3.py',
        'setup_hierarchy_v3.py','setup_lifecycle_v3.py','formation_motif_v3.py','impulse_origin_v3.py',
        'entry_window_contract_v3.py','entry_displacement_v3.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/price_reference_adapter_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,economic_cure='OPEN',adapter_deployed=False,tests_each_host=35,
        source_entry_admission_installed=False,financial_changes=0),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n in (names[0],names[3]):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

def publish_native_reference():
    names=['successor_delayed_native_trace_20261013_v1.json','successor_delayed_native_analysis_20261013_v2.json',
        'successor_delayed_native_analysis_20261013_local_v2.json','successor_delayed_native_reference_review_20261013.md']
    if sha(STAGE/names[0])!='8cd177ccc4c9107b73a432a53fd8b3004d0d5655389fe1b8cec991e9b385e6bc':raise ValueError('trace_pin')
    result=json.loads((STAGE/names[1]).read_bytes())
    if result!=json.loads((STAGE/names[2]).read_bytes()) or result['trace_decisions']!=34:
        raise ValueError('whole_trace_parity')
    if result['source_sha256']!=sha(STAGE/names[0]):raise ValueError('trace_parent')
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':
        raise ValueError('live_native_drift')
    if sha(ROOT/'execution_layer_v4/successor_demo_consumer_v2.py')!='7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a':
        raise ValueError('live_consumer_drift')
    names+=['tools/'+n for n in ('capture_successor_delayed_native_trace.py','analyze_successor_delayed_native_trace.py',
        'test_successor_delayed_native_trace.py','test_successor_entry_window_contract_v3.py',
        'run_successor_latest_cash_stage.py','publish_successor_ready_cash_followup.py')]
    names+=['research_lab/cpc_successor_v1/'+n for n in ('entry_window_contract_v3.py','entry_displacement_v3.py',
        'entry_window_v2.py','barrier_inventory_v2.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/native_reference_contract_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,economic_cure='OPEN',contract_deployed=False,financial_changes=0,
        tests_each_host=16,legacy_financial_decisions_preserved=True),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n in (names[1],names[3]):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

def publish_six_clock():
    names=['successor_six_clock_controls_20261013_v1.json','successor_six_clock_analysis_20261013_v2.json',
        'successor_six_clock_analysis_20261013_local_v2.json','successor_twelve_owned_sources_20261013_v1.json',
        'successor_twelve_source_analysis_20261013_v2.json','successor_twelve_source_analysis_20261013_local_v2.json',
        'successor_six_clock_membership_20261013.json','successor_six_clock_complete_cohort_review_20261013.md']
    source=json.loads((STAGE/names[0]).read_bytes())
    if sha(STAGE/names[0])!='f7f1302e1cd4862c1f99dc6875db7f925cf6f12258453362e42393f847a1b5ad':raise ValueError('source_pin')
    result=json.loads((STAGE/names[1]).read_bytes());own=json.loads((STAGE/names[4]).read_bytes())
    if result!=json.loads((STAGE/names[2]).read_bytes()) or own!=json.loads((STAGE/names[5]).read_bytes()):
        raise ValueError('whole_platform_parity')
    if result['exact_pattern_pairs']!=3132 or result['matched_owners']!=12 or own['measured']!=12:
        raise ValueError('whole_scope')
    from research_lab.cpc_successor_v1.full_universe_contract_v2 import validate_full_universe
    manifest_raw=(STAGE/names[6]).read_bytes();manifest=json.loads(manifest_raw)
    if (sha(STAGE/names[6])!=source['original_membership_proof']['raw_sha256']
            or list(validate_full_universe(manifest))!=source['observed_receipt_symbols']
            or {p['membership_sha256'] for p in source['patterns']}!={manifest['membership_sha256']}):
        raise ValueError('original_membership_seal')
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':
        raise ValueError('native_drift')
    names+=['tools/'+n for n in ('capture_successor_same_clock_controls.py','analyze_successor_same_clock_controls.py',
        'test_successor_same_clock_controls.py','capture_successor_owned_source_pointers.py','capture_successor_eleven_sources.py',
        'capture_successor_short_cluster_sources.py','analyze_successor_eleven_sources.py','test_successor_eleven_sources.py',
        'analyze_successor_latest_cash_execution.py','analyze_successor_impulse_origin.py','analyze_successor_native_source_shape.py',
        'run_successor_latest_cash_stage.py','publish_successor_ready_cash_followup.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/six_clock_complete_cohort_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,economic_cure='OPEN',financial_changes=0,tests_each_host=44,
        source_clocks_selected_retrospectively=True,within_clock_all_arms=True),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n in (names[1],names[4],names[7]):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

def publish_eleven():
    source='successor_eleven_sources_20261013_v1.json'
    if sha(STAGE/source)!='6be0aba413e3b8a3ba02476c97d690e74e09246705ffd2aee0c10b9e87b343fb':raise ValueError('original_source_pin')
    name='successor_eleven_source_analysis_20261013'
    result=json.loads((STAGE/(name+'_v1.json')).read_bytes())
    if result!=json.loads((STAGE/(name+'_local_v1.json')).read_bytes()) or result['measured']!=11:
        raise ValueError('whole_eleven_parity')
    if result['source_sha256']!=sha(STAGE/source):raise ValueError('analysis_parent')
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':
        raise ValueError('native_drift')
    report='successor_eleven_original_source_review_20261013.md'
    names=[source,name+'_v1.json',name+'_local_v1.json',report]
    names.extend('tools/'+n for n in ('capture_successor_eleven_sources.py','capture_successor_short_cluster_sources.py',
        'analyze_successor_eleven_sources.py','test_successor_eleven_sources.py','analyze_successor_impulse_origin.py',
        'analyze_successor_native_source_shape.py','run_successor_latest_cash_stage.py','publish_successor_ready_cash_followup.py'))
    names.extend('research_lab/cpc_successor_v1/'+n for n in ('impulse_origin_v3.py','entry_displacement_v3.py',
        'setup_lifecycle_v3.py','formation_motif_v3.py'))
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/eleven_original_sources_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,economic_cure='OPEN',runtime_authority='NONE',tests_each_host=6,
        complete_birth_cohort=False,financial_changes=0),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n in (source,name+'_v1.json',report):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

def main():
    if sys.argv[1:]==['--entry-roles']:publish_entry_roles();return
    if sys.argv[1:]==['--whole-price']:publish_whole_price();return
    if sys.argv[1:]==['--price-isolation']:publish_price_planner(isolation=True);return
    if sys.argv[1:]==['--price-planner']:publish_price_planner();return
    if sys.argv[1:]==['--price-adapter']:publish_price_adapter();return
    if sys.argv[1:]==['--native-reference']:publish_native_reference();return
    if sys.argv[1:]==['--six-clock']:publish_six_clock();return
    if sys.argv[1:]==['--eleven']:publish_eleven();return
    cash='successor_latest_cash_execution_20261013T1710'
    timing='successor_ready_cohort_natural_analysis_20261013'
    for prefix in (cash,timing):
        if json.loads((STAGE/(prefix+'_v1.json')).read_bytes())!=json.loads((STAGE/(prefix+'_local_v1.json')).read_bytes()):
            raise ValueError('whole_platform_result_mismatch')
    result=json.loads((STAGE/(cash+'_v1.json')).read_bytes())
    ready=json.loads((STAGE/(timing+'_v1.json')).read_bytes())
    if result['actual_new_count']!=11 or result['statistics']['ALL']['exact_order_cash_gross_matches']!=11:
        raise ValueError('closure_scope')
    if ready['natural_samples']!=2 or ready['consumer_sha256']!='7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a':
        raise ValueError('natural_scope')
    if sha(ROOT/'execution_layer_v4/successor_demo_consumer_v2.py')!=ready['consumer_sha256']:
        raise ValueError('consumer_drift')
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!=result['native_sha256']:
        raise ValueError('source_drift')
    report='successor_ready_and_cash_followup_20261013.md'
    names=[report,'successor_ready_cohort_natural_20261013_v1.json','successor_current_loss_delta_20261013T1710_v1.json']
    for prefix in (cash,timing):names.extend((prefix+'_v1.json',prefix+'_local_v1.json'))
    names.extend('tools/'+n for n in ('capture_successor_natural_read_timing.py','run_successor_latest_cash_stage.py',
        'analyze_successor_latest_cash_execution.py','analyze_successor_natural_read_timing.py','publish_successor_ready_cash_followup.py'))
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/ready_cash_followup_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,economic_cure='OPEN',runtime_authority='NONE',financial_changes=0,
        natural_protection_overlap_verified=False),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in (report,cash+'_v1.json',timing+'_v1.json'):immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
            ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

if __name__=='__main__':main()
