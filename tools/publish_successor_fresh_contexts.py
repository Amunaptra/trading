"""Seal six-after212 input/replay; preserve old immutable packets/live code."""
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
    pin='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native)!=pin:raise ValueError('native_drift')
    source='successor_fresh_six_contexts_20261012_v1.json';result='successor_fresh_context_analysis_20261012_v2.json'
    if sha(STAGE/source)!='88683800de9ccb69165f30273b5313c5405dad2325298d72a089900be4c5872e':raise ValueError('source_pin')
    if sha(STAGE/result)!='ecdc0ef8572ab8c82473d8c72d14564d843c73d561528f8e82857554cef22697':raise ValueError('result_pin')
    r=json.loads((STAGE/result).read_bytes());s=json.loads((STAGE/source).read_bytes())
    local='successor_fresh_context_analysis_local_same_input_20261012_v2.json'
    if r!=json.loads((STAGE/local).read_bytes()):raise ValueError('local_replay')
    if r['denominator']!=6 or r['unknown'] or r['native_replay']['comparables']!=6 or r['cohort']!='FRESH_SIX_AFTER212':raise ValueError('scope')
    if not s['proof']['terminal_head_verified'] or s['proof']['actual_scanner_sha256']!=sha(STAGE/'tools/read_successor_verified_prefix_tail.py'):
        raise ValueError('scanner_provenance')
    names=[source,result,local,'successor_fresh_six_cohort_20261012_v1.json',
        'successor_fresh_context_contract_20261012.md','successor_fresh_context_review_20261012.md',
        'tools/run_successor_fresh_contexts.py','tools/analyze_successor_fresh_contexts.py',
        'tools/test_successor_fresh_contexts.py','tools/run_successor_fresh_context_analysis_stage.py',
        'tools/read_successor_verified_prefix_tail.py','tools/publish_successor_fresh_contexts.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/fresh_context_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=pin,economic_cure='OPEN',runtime_authority='NONE',
        prior_cache_reference='latest_context_pack_v1/successor_native_geometry_ohlc_20261011_v1.json.gz',
        prior_cache_sha256=s['proof']['prior_cache_sha256']),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n,h in hashes.items():
        if sha(pack/n)!=h:raise ValueError('packet_verify')
    for n in (source,result,'successor_fresh_context_contract_20261012.md','successor_fresh_context_review_20261012.md'):
        immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
