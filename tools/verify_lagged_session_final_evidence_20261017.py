"""Final pure tests, sealed official-input/result links and financial guards."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/lagged_session_source_20261017')
sys.path.insert(0,str(ROOT))
import research_lab.alpha_program_v1 as alpha
import research_lab.alpha_program_v1.tests as tests
import tools
alpha.__path__=[str(STAGE/'research_lab/alpha_program_v1'),*alpha.__path__]
tests.__path__=[str(STAGE/'research_lab/alpha_program_v1/tests'),*tests.__path__]
tools.__path__=[str(STAGE/'tools'),*tools.__path__]


def main():
    output=STAGE/'final_evidence_proof_v1.json'
    if output.exists():raise ValueError('immutable_proof')
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    suite=unittest.defaultTestLoader.loadTestsFromNames(['research_lab.alpha_program_v1.tests.test_lagged_session_proposal_v1','tools.test_lagged_session_price_screen_20261017'])
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful() or result.testsRun!=18 or result.skipped:raise ValueError('18tests_required')
    read=lambda name:json.loads((STAGE/name).read_text())
    manifest=read('official_manifest_v1.json');cached=read('price_screen_v1.json');v1=read('official_price_screen_v1.json');v2=read('official_price_screen_v2.json');independent=read('price_verification_v1.json')
    if not manifest['state']=='COMPLETE' or len(manifest['files'])!=14:raise ValueError('all14official_files')
    for item in manifest['files']:
        if guard.sha(Path(item['path']))!=item['sha256']:raise ValueError('official_archive_identity')
    if manifest['output_sha256']!=guard.sha(STAGE/'official_price_screen_v1.json'):raise ValueError('official_output_link')
    if v2['original_v1_sha256']!=manifest['output_sha256'] or v2['official_manifest_sha256']!=guard.sha(STAGE/'official_manifest_v1.json'):
        raise ValueError('v2_provenance')
    if cached['assets']!=v1['assets'] or v1['assets']!=v2['assets']:raise ValueError('all_asset_results_equal')
    if v1['rows']!=v2['rows'] or len(v2['rows'])!=244:raise ValueError('all244rows_retained')
    if not all(all(row[k] for k in ('same_quality','same_proposal_id','same_side','same_components')) for row in v1['cache_comparisons']):
        raise ValueError('all_cached_official_components')
    if independent['price_screen_sha256']!=guard.sha(STAGE/'price_screen_v1.json') or not independent['independent_directions_and_all_components_equal']:
        raise ValueError('independent_decimal_source_proof')
    guard.guards()
    proof=dict(tests_passed=18,official_files_verified=14,cdn_requests=manifest['requests'],all244rows_retained=True,
        independent_directions_and_cash_components_verified=True,old_cache_and_official_all_outputs_equal=True,
        inherited_metadata_corrected_without_financial_changes=True,financial_pins_unchanged=True,
        runtime_changes=0,financial_writes=0,verification_exchange_requests=0,
        economic_source_qualified=False,artifacts_sha256={name:guard.sha(STAGE/name) for name in (
            'price_screen_v1.json','price_verification_v1.json','official_manifest_v1.json','official_price_screen_v1.json','official_price_screen_v2.json')})
    with output.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
