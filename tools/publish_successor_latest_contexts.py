"""Immutable all-six source packet; never deploy the research reader or policy."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    expected='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    source='successor_latest_six_contexts_20261012_v1.json'
    result='successor_latest_context_analysis_20261012_v1.json'
    local='successor_latest_context_analysis_20261012_local_v1.json'
    contract='successor_latest_context_contract_20261012.md'
    report='successor_latest_context_review_20261012.md'
    pins={source:'9d22261bc960faa64965246709331f5383fee10c751c3bf7a713090616c66e62',
        result:'54d2e02d38007ee1a9eddc164bfb09992df9a8929b3f5566601c0db9d8f8b163',
        'successor_native_geometry_ohlc_20261011_v1.json.gz':'dd13f5913a6a11778bc1b6924ee5dd117ca8599034494f9add23e38e6b21842a'}
    if sha(native)!=expected:raise ValueError('native_drift')
    for n,p in pins.items():
        if sha(STAGE/n)!=p:raise ValueError('pin:'+n)
    r=json.loads((STAGE/result).read_bytes());s=json.loads((STAGE/source).read_bytes())
    if r!=json.loads((STAGE/local).read_bytes()):raise ValueError('local_replay')
    if r['denominator']!=6 or r['unknown'] or r['native_replay']['comparables']!=6:raise ValueError('all_six')
    if (r['implementation_sha256']!=sha(STAGE/'tools/analyze_successor_latest_contexts.py')
            or s['proof']['actual_scanner_sha256']!=sha(STAGE/'tools/read_successor_verified_prefix_tail.py')
            or not s['proof']['terminal_head_verified']):raise ValueError('implementation_provenance')
    names=(*pins,local,contract,report,'successor_latest_six_cohort_20261012_v1.json',
        'successor_latest_stops_verified_20261012_v1.json','tools/read_successor_verified_prefix_tail.py',
        'tools/read_successor_committed_window.py','tools/test_successor_verified_prefix_tail.py',
        'tools/test_successor_midnight_tail.py','tools/run_successor_latest_contexts.py',
        'tools/extract_successor_remaining_entry_sources.py','tools/extract_successor_holdout_evidence.py',
        'tools/extract_successor_frozen_contexts.py','tools/analyze_successor_latest_contexts.py',
        'tools/test_successor_latest_contexts.py','tools/audit_successor_entry_information_use.py',
        'tools/audit_successor_remaining_signal_origin.py','tools/audit_successor_context_archetypes.py',
        'tools/attribute_successor_risk_weights.py','tools/analyze_successor_impulse_origin.py',
        'tools/analyze_successor_native_source_shape.py',
        'research_lab/cpc_successor_v1/impulse_origin_v3.py',
        'research_lab/cpc_successor_v1/setup_lifecycle_v3.py',
        'research_lab/cpc_successor_v1/formation_motif_v3.py')
    hashes={n:sha(STAGE/n) for n in names}
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/latest_context_pack_v1'
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=expected,runtime_authority='NONE',economic_cure='OPEN'),
        sort_keys=True,indent=2)+'\n').encode()
    manifest=pack/'manifest.json'
    if manifest.exists():
        if manifest.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as out:out.write(payload)
    for n in names:
        if sha(pack/n)!=hashes[n]:raise ValueError('packet_mismatch')
    for n in (source,result,contract,report):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=expected:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
