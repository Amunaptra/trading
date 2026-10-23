"""Seal causal-context counterfactuals / ideal bounds; no financial deployment."""
import hashlib,json,shutil,sys
from pathlib import Path
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    pair=['successor_first_hour_bracket_bounds_20261015_local_v1.json','successor_first_hour_bracket_bounds_20261015_v1.json']
    a,b=[json.loads((STAGE/n).read_bytes()) for n in pair]
    if a!=b or a['source_event_count']!=33:raise ValueError('bound_full_parsed_parity')
    if any(float(a['component_arithmetic_sums'][k])>=0 for k in ('upper_trigger_r','upper_100_notional_quote_arithmetic')):
        raise ValueError('ideal_component_bound_negative')
    replay_name='successor_all_wait_context_replay_20261015_v1.json';replay=json.loads((STAGE/replay_name).read_bytes())
    paths_name='successor_context_counterfactual_paths_20261015_v1.json';paths=json.loads((STAGE/paths_name).read_bytes())
    if len(replay['rows'])!=416 or sum(r['context_rebuilt'] for r in replay['rows'])!=344:raise ValueError('full_context_scope')
    if paths['context_rebuilt']!=344 or len(paths['rows'])!=1 or paths['rows'][0]['symbol']!='LSKUSDT':raise ValueError('additional_source_scope')
    if sha(STAGE/replay_name)!=paths['input_sha256']['replay']:raise ValueError('context_replay_input_pin')
    if sha(STAGE/'tools/probe_successor_original_context_readiness.py')!=replay['implementation_sha256']:raise ValueError('context_code_pin')
    if sha(STAGE/'tools/analyze_successor_bracket_bounds.py')!=a['implementation_sha256']:raise ValueError('bounds_code_pin')
    if sha(STAGE/'tools/analyze_successor_context_counterfactual.py')!=paths['implementation_sha256']:raise ValueError('path_code_pin')
    report='successor_context_reconstruction_and_bracket_bounds_20261015.md'
    names=[*pair,replay_name,paths_name,report,
        'successor_context_arrival_20261015_v1.json','successor_original_context_readiness_20261015_v1.json',
        'successor_first_reload_hour_cohort_20261015_v1.json','successor_first_reload_hour_analysis_20261015_v1.json',
        'successor_first_reload_hour_index_20261015_v1.json',
        *['tools/'+n+'.py' for n in ('capture_successor_context_arrival','probe_successor_original_context_readiness',
            'analyze_successor_context_counterfactual','analyze_successor_bracket_bounds',
            'test_successor_context_counterfactual','test_successor_context_arrival','test_successor_bracket_bounds',
            'run_successor_joint_cash_stage','publish_successor_context_readiness_pack')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-15/context_readiness_bounds_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    manifest=dict(files=hashes,helper_tests_each_host=13,full_canonical_replay_host='NAS_ONLY',
        bounds_full_parsed_parity=True,original_cache_snapshot_proof=False,
        original_full_canonical_input_snapshot_exported=False,live_changes=False,
        exchange_requests=0,economic_cure=False)
    raw=json.dumps(manifest,sort_keys=True,indent=2)+'\n';target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=raw:raise ValueError('manifest_collision')
    else:
        with target.open('x') as f:f.write(raw)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
