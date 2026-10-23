"""Correct inherited cache-only metadata after completed official replay."""
import hashlib
import json
from pathlib import Path


def seal(original,manifest):
    if manifest['state']!='COMPLETE' or len(manifest['files'])!=14:raise ValueError('complete_official_manifest')
    if original['authoritative_archives_verified']!=14 or not original['official_archive_inputs']:raise ValueError('official_replay_required')
    result=json.loads(json.dumps(original))
    # The shared pure calculator's old label is retained as a documented alias;
    # no row, price, direction or cash component is changed by this correction.
    result.update(conditional_old_cache_not_exact_paper_replay=False,not_exact_paper_replay=True,
                  measurement_input_basis='OFFICIAL_CDN_ARCHIVES_CHECKSUM_VERIFIED',
                  legacy_row_quality_label_not_input_provenance=True,
                  settlement_mark_and_execution_receipts_still_unverified=True,
                  metadata_correction_only=True)
    if result['rows']!=original['rows'] or result['assets']!=original['assets']:raise ValueError('financial_output_changed')
    return result


def main():
    stage=Path('/tmp/lagged_session_source_20261017');output=stage/'official_price_screen_v2.json'
    if output.exists():raise ValueError('immutable_output')
    raw=(stage/'official_price_screen_v1.json').read_bytes();manifest_raw=(stage/'official_manifest_v1.json').read_bytes()
    manifest=json.loads(manifest_raw)
    if hashlib.sha256(raw).hexdigest()!=manifest['output_sha256']:raise ValueError('sealed_v1_identity')
    for item in manifest['files']:
        if hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()!=item['sha256']:raise ValueError('official_file_changed')
    result=seal(json.loads(raw),manifest)
    result.update(original_v1_sha256=hashlib.sha256(raw).hexdigest(),official_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest())
    with output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(dict(metadata_correction_only=True,rows=len(result['rows']),
                         output_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),exchange_requests=0,financial_writes=0)))


if __name__=='__main__':main()
