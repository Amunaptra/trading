"""Pin whole research cohort and independent proof without runtime promotion."""
import json
from pathlib import Path
import shutil
import sys
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def main():
    native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!=native:raise ValueError('native_drift')
    cohort=STAGE/'hourly_auction_cohort_20261013_v1'
    manifest=cohort/'manifest.json'
    if sha(manifest)!='d25145ab85219d22112710a793ff75623c07fb2f2b1f70fda70bed9d0798c280':raise ValueError('whole_cohort_pin')
    source=json.loads(manifest.read_bytes())
    proof_name='successor_hourly_auction_independent_proof_20261013_v1.json'
    proof=json.loads((STAGE/proof_name).read_bytes())
    for field in ('all87600_hours_exact','all_candidate_ownership_events_exact',
                  'all_observation_geometry_and_identity_exact','independent_raw_minute_price_paths_verified'):
        if proof[field] is not True:raise ValueError(field)
    if proof['cohort_manifest_sha256']!=sha(manifest) or source['economic_validation'] or source['runtime_authority']!='NONE':
        raise ValueError('economic_boundary')
    if len(source['results'])!=10 or source['hourly_rows']!=87600 or not source['all_symbols_complete']:
        raise ValueError('incomplete_scope')
    for p,digest in source['source_hashes'].items():
        if sha(Path(p))!=digest:raise ValueError('tested_source_drift')
    verifier='tools/verify_successor_hourly_auction_discovery.py'
    if proof['source_sha256']!=sha(STAGE/verifier):raise ValueError('verifier_drift')
    names=['hourly_auction_cohort_20261013_v1/manifest.json',proof_name,
        'successor_hourly_auction_cohort_review_20261013.md','successor_hourly_auction_cohort_contract_20261013.md',
        'successor_hourly_failed_auction_contract_20261013.md',
        'research_lab/cpc_successor_v1/hourly_auction_observer_v1.py',
        'research_lab/cpc_successor_v1/hourly_failed_auction_v1.py',
        'research_lab/cpc_successor_v1/setup_lifecycle_v3.py','research_lab/cpc_successor_v1/formation_motif_v3.py']
    names += ['tools/'+n for n in ('analyze_successor_hourly_auction_cohort.py',
        'run_successor_hourly_auction_cohort_stage.py','test_successor_hourly_auction_observer.py',
        'test_successor_hourly_auction_paths.py','test_successor_hourly_auction_oracle.py',
        'test_successor_hourly_failed_auction.py','verify_successor_hourly_auction_discovery.py',
        'publish_successor_hourly_auction_cohort.py','verify_successor_minute_archives.py',
        'download_successor_minute_archives.py','analyze_successor_historical_price_layer.py',
        'analyze_successor_historical_aggressor_flow.py')]
    for result in source['results']:
        p=cohort/(result['symbol']+'.json')
        if sha(p)!=result['sha256']:raise ValueError('symbol_drift')
        names.append('hourly_auction_cohort_20261013_v1/'+p.name)
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/hourly_auction_cohort_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    body=(json.dumps(dict(files=hashes,native_sha256=native,runtime_authority='NONE',economic_cure='OPEN',
        financial_changes=0,combined_source_qualified=False,unseen_validation=False),sort_keys=True,indent=2)+'\n').encode()
    output=pack/'manifest.json'
    if output.exists():
        if output.read_bytes()!=body:raise ValueError('manifest_collision')
    else:
        with output.open('xb') as f:f.write(body)
    for n in (proof_name,'successor_hourly_auction_cohort_review_20261013.md','successor_hourly_auction_cohort_contract_20261013.md'):
        immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
