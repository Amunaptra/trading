"""Seal negative cold result; publish only backed-up first ops sections."""
import json
from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import immutable_copy,sha
from tools.publish_successor_full_docs import main as publish_docs


def main():
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':raise ValueError('native_drift')
    cohort=STAGE/'hourly_auction_acceptance_cohort_20261016_v1'
    if sha(cohort/'manifest.json')!='dd3c6a6fe285962e11ef06d0227b1dcb5fa7b38dcaab764e1631a0bf1201e18c':raise ValueError('complete_cohort_pin')
    m=json.loads((cohort/'manifest.json').read_bytes())
    for path,h in m['source_hashes'].items():
        if sha(Path(path))!=h:raise ValueError('tested_code_or_contract_drift')
    proof_name='successor_exterior_acceptance_independent_proof_20261016_v1.json'
    proof=json.loads((STAGE/proof_name).read_bytes())
    for k in ('all87600_hours_exact','all_candidate_ownership_events_exact','all_observation_geometry_and_identity_exact','independent_raw_minute_price_paths_verified'):
        if proof[k] is not True:raise ValueError('independent_verification:'+k)
    if proof['cohort_manifest_sha256']!=sha(cohort/'manifest.json') or proof['source_sha256']!=sha(STAGE/'tools/verify_successor_hourly_auction_discovery.py'):raise ValueError('oracle_hash')
    comparison_name='successor_exterior_acceptance_comparison_20261016_v1.json'
    comp=json.loads((STAGE/comparison_name).read_bytes())
    if not comp['full_candidate_denominator_preserved'] or comp['revised_manifest_sha256']!=sha(cohort/'manifest.json'):raise ValueError('comparison_identity')
    report='successor_exterior_balance_review_20261016.md'
    names=[proof_name,comparison_name,report,'successor_exterior_balance_contract_20261016.md',
        'hourly_auction_acceptance_cohort_20261016_v1/manifest.json',
        *['research_lab/cpc_successor_v1/'+n+'.py' for n in ('hourly_auction_acceptance_v2','hourly_auction_observer_v1','hourly_failed_auction_v1','setup_lifecycle_v3','formation_motif_v3')],
        *['tools/'+n+'.py' for n in ('analyze_successor_hourly_auction_cohort','verify_successor_hourly_auction_discovery','compare_successor_hourly_acceptance','test_successor_hourly_acceptance','test_successor_acceptance_comparison','test_successor_hourly_auction_oracle','test_successor_hourly_auction_observer','test_successor_hourly_auction_paths','test_successor_hourly_failed_auction','publish_successor_exterior_acceptance')]]
    for item in m['results']:
        name='hourly_auction_acceptance_cohort_20261016_v1/'+item['symbol']+'.json'
        if sha(STAGE/name)!=item['sha256']:raise ValueError('complete_symbol_hash')
        names.append(name)
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-16/exterior_balance_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    body=json.dumps(dict(files=hashes,tests_each_host=55,independent_full_raw_history_verified=True,
        live_source_changed=False,combined_economic_qualification=False,unseen_validation=False,
        financial_changes=0,exchange_requests=0,dependency_reference='original immutable hourly auction and minute-archive packs'),sort_keys=True,indent=2)+'\n'
    target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=body:raise ValueError('immutable_manifest_collision')
    else:
        with target.open('x') as f:f.write(body)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    text=(STAGE/report).read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if text.count(begin)!=1 or text.count(end)!=1:raise ValueError('single_ops_section')
        note=text.split(begin)[1].split(end)[0].strip()+'\n'
        out=Path('/tmp/successor_full_docs')/dest;out.parent.mkdir(parents=True,exist_ok=True);out.write_text(note)
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
