"""Archive reviewed cold evidence and backup/merge operational sections only."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'.')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs
from tools.analyze_successor_market_component import SOURCES

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')

def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    expected='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native)!=expected:raise ValueError('native_drift')
    reports=('successor_prior_level_trading_contract_20261011.md',
        'successor_prior_level_trading_review_20261011.md','successor_prior_level_trading_20261011_v2.json')
    names=('tools/analyze_successor_prior_level_trading.py','tools/test_successor_prior_level_trading.py',
        'tools/analyze_successor_impulse_origin.py',
        'research_lab/cpc_successor_v1/impulse_origin_v3.py',
        'research_lab/cpc_successor_v1/setup_lifecycle_v3.py',
        'research_lab/cpc_successor_v1/formation_motif_v3.py',*SOURCES,*reports)
    hashes={name:sha(STAGE/name) for name in names}
    result=json.loads((STAGE/reports[-1]).read_text())
    if hashes[reports[-1]]!='2e4f425c5f8122234b6825baa295e21b038932b978c004247b3a6ce6f6dbf94c':raise ValueError('result_drift')
    if result['implementation_sha256']!=hashes[names[0]]:raise ValueError('code_provenance')
    for name,(_,pin) in SOURCES.items():
        if hashes[name]!=pin:raise ValueError('prefix_drift')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-11/prior_level_trading_pack_v1'
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=expected,input_pins=result['input_pins'],
        runtime_authority='NONE',economic_cure='OPEN'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names:
        if sha(pack/name)!=hashes[name]:raise ValueError('packet_mismatch')
    for name in reports:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    if sha(native)!=expected:raise ValueError('native_changed')
    for source,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/source,target)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))

if __name__=='__main__':main()
