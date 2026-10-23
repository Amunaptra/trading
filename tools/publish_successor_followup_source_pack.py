"""Retain original later decisions and notes; no runtime-code publication."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0, str(ROOT))
import tools
tools.__path__ = [str(STAGE / 'tools'), *tools.__path__]
from tools.publish_successor_context_followup_pack import immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def main():
    lifecycle = sys.argv[1:] == ['--lifecycle']
    source = 'successor_matched_followup_sources_20261015_v1.json'
    raw = (STAGE / source).read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'aa9177e6df77a4547bf6b2b2b950925fab7bae6536ee60e814954fccddd5ece9':
        raise ValueError('frozen_original_source_hash')
    if gzip.decompress((STAGE / (source + '.gz')).read_bytes()) != raw:
        raise ValueError('compressed_source_parity')
    pair = (['successor_followup_lifecycle_bounds_20261015_local_v2.json',
             'successor_followup_lifecycle_bounds_20261015_v2.json'] if lifecycle else
            ['successor_matched_followup_source_analysis_20261015_local_v1.json',
             'successor_matched_followup_source_analysis_20261015_v1.json'])
    a, b = [json.loads((STAGE / n).read_bytes()) for n in pair]
    if a != b or a['measured'] != 16 or (a['stop_activation_exclusions'] != 10 if lifecycle else a['groups']['ALL']['net'] != '-3.10623713'):
        raise ValueError('full_analysis_parity')
    report = ('successor_followup_full_lifecycle_mark_review_20261016.md' if lifecycle else
              'successor_followup_original_decisions_review_20261015.md')
    names = [source, source + '.gz', report,
             'successor_matched_followup_source_analysis_20261015_v1.json',
             'successor_matched_followup_source_analysis_20261015_local_v1.json',
             'successor_matched_followup_cash_20261015_v1.json',
             'successor_matched_followup_epochs_20261015_v1.json',
             'successor_current_loss_delta_20261015_matched_followup_v1.json']
    names += ['tools/' + n + '.py' for n in (
        'capture_successor_joint_sources', 'capture_successor_eleven_sources',
        'capture_successor_short_cluster_sources', 'analyze_successor_joint_sources',
        'analyze_successor_eleven_sources', 'analyze_successor_native_source_shape',
        'analyze_successor_impulse_origin', 'test_successor_followup_sources',
        'test_successor_joint_sources', 'run_successor_joint_cash_stage',
        'publish_successor_followup_source_pack')]
    if lifecycle:
        names += [*pair, 'successor_followup_lifecycle_mark_20261015_v1.json',
                  'successor_followup_owned_excursions_20261015_v1.json',
                  *['tools/' + n + '.py' for n in ('collect_successor_post_reload_mark_bounds',
                    'collect_successor_demo_mark_paths', 'capture_successor_owned_excursions',
                    'analyze_successor_entry_minute_bounds', 'test_successor_entry_minute_bounds',
                    'test_successor_followup_lifecycle_bounds', 'test_successor_followup_mark_collection',
                    'successor_entry_cash_identity')]]
    pack = ROOT / ('data_lake/cpc_successor/research/unselected_formation/2026-10-16/lifecycle_mark16_pack_v1'
                   if lifecycle else 'data_lake/cpc_successor/research/unselected_formation/2026-10-15/later_source16_pack_v1')
    hashes = {n: hashlib.sha256((STAGE / n).read_bytes()).hexdigest() for n in names}
    for n in names:
        immutable_copy(STAGE / n, pack / n)
    manifest = dict(files=hashes, full_parsed_analysis_parity=True,
                    helper_tests_each_host=11 if lifecycle else 7, exchange_requests=16 if lifecycle else 0, financial_writes=0,
                    live_source_changed=False, economic_cure=False,
                    cold_dependency_reference='preceding immutable source/price-owner packs')
    target = pack / 'manifest.json'
    text = json.dumps(manifest, sort_keys=True, indent=2) + '\n'
    if target.exists():
        if target.read_text() != text:
            raise ValueError('immutable_manifest_collision')
    else:
        with target.open('x') as f:
            f.write(text)
    immutable_copy(STAGE / report, ROOT / 'research_lab/reports' / report)
    for name, dest in [('CURRENT_PROJECT_HANDOFF.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                       ('CHANGELOG_AFTER_FULL_BACKUP.md', 'CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target = Path('/tmp/successor_full_docs') / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(STAGE / name, target)
    sys.argv = ['publish', '--ops-only']
    publish_docs()
    print('sealed=' + str(pack))


if __name__ == '__main__':
    main()
