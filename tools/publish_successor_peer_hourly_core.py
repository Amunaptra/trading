"""Seal research evidence; never promote a financial module."""
import json
from pathlib import Path
import shutil
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0, str(ROOT))
import tools
tools.__path__ = [str(STAGE/'tools'), *tools.__path__]
from tools.publish_successor_context_followup_pack import sha, immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def main():
    native = 'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py') != native:
        raise ValueError('native_drift')
    result = 'successor_peer_direction_information_20261013_v1.json'
    local = 'successor_peer_direction_information_20261013_local_v1.json'
    digest = '7b0031494ed9d8b681cdc9830b13f6c8d198885b32a0c84cca25f1cf074ee99f'
    if sha(STAGE/result) != digest or (STAGE/result).read_bytes() != (STAGE/local).read_bytes():
        raise ValueError('platform_drift')
    peer = json.loads((STAGE/'successor_peer_direction_information_proof_20261013_v1.json').read_bytes())
    for field in ('all43848_known_labels_exact', 'all45414_features_counts_statuses_exact',
                  'all84_score_blocks_recomputed', 'full_platform_bytes_equal'):
        if peer[field] is not True:
            raise ValueError(field)
    if peer['result_sha256'] != digest or peer['economic_validation']:
        raise ValueError('proof_boundary')
    core_name = 'successor_hourly_auction_core_proof_20261013_v1.json'
    core = json.loads((STAGE/core_name).read_bytes())
    module = 'research_lab/cpc_successor_v1/hourly_failed_auction_v1.py'
    contract = 'successor_hourly_failed_auction_contract_20261013.md'
    if core['module_sha256'] != sha(STAGE/module) or core['contract_sha256'] != sha(STAGE/contract):
        raise ValueError('tested_core_drift')
    if core['test_count'] != 62 or core['skips'] or core['runtime_authority'] != 'NONE' or core['financial_changes']:
        raise ValueError('core_boundary')
    if any(core[k] for k in ('continuous_universe_owner_implemented', 'economic_cohort_implemented', 'live_source_implemented')):
        raise ValueError('scope_drift')
    peer_contract = 'successor_peer_direction_information_contract_20261013.md'
    peer_code = 'tools/analyze_successor_peer_direction_information.py'
    if peer['contract_sha256'] != sha(STAGE/peer_contract) or peer['implementation_sha256'] != sha(STAGE/peer_code):
        raise ValueError('tested_peer_drift')
    archive = ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-10/committed_archive_v1.json'
    if sha(archive) != peer['archive_sha256']:
        raise ValueError('archive_drift')
    review = 'successor_peer_information_and_hourly_auction_review_20261013.md'
    names = [result, local, 'successor_peer_direction_information_proof_20261013_v1.json', core_name,
             module, contract, peer_contract, peer_code, review]
    names += ['tools/'+n for n in ('test_successor_hourly_failed_auction.py',
              'test_successor_peer_direction_information.py', 'verify_successor_peer_direction_information.py',
              'run_successor_hourly_auction_stage.py', 'run_successor_peer_direction_stage.py',
              'publish_successor_peer_hourly_core.py')]
    names += ['research_lab/cpc_successor_v1/'+n for n in ('setup_lifecycle_v3.py', 'formation_motif_v3.py')]
    pack = ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/peer_information_and_hourly_auction_core_pack_v1'
    hashes = {n: sha(STAGE/n) for n in names}
    for n in names:
        immutable_copy(STAGE/n, pack/n)
    payload = (json.dumps(dict(files=hashes, native_sha256=native,
               archive=dict(path=str(archive), sha256=sha(archive)), runtime_authority='NONE',
               financial_changes=0, economic_cure='OPEN'), sort_keys=True, indent=2)+'\n').encode()
    target = pack/'manifest.json'
    if target.exists():
        if target.read_bytes() != payload:
            raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:
            out.write(payload)
    for n in (result, local, core_name, review, contract, peer_contract,
              'successor_peer_direction_information_proof_20261013_v1.json'):
        immutable_copy(pack/n, ROOT/'research_lab/reports'/n)
    for src, dest in [('CURRENT_PROJECT_HANDOFF.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                      ('CHANGELOG_AFTER_FULL_BACKUP.md', 'CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target = Path('/tmp/successor_full_docs')/dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(STAGE/src, target)
    sys.argv = ['ops', '--ops-only']
    publish_docs()
    print('sealed='+str(pack))


if __name__ == '__main__':
    main()
