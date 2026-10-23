"""Immutable cold packet, not runtime promotion; guarded ops-only document merge."""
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
    expected={
        'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
        'research_lab/cpc_successor_v1/public_5m_feed_v2.py':'05e80004e7b9f074f939a65d7486bd4bd0a771828b18357259b44e213284f63a'}
    if any(sha(ROOT/name)!=pin for name,pin in expected.items()):raise ValueError('live_source_drift')
    proofs=['successor_aggressor_flow_'+host+'_proof_20261012_v1.json' for host in ('local','nas')]
    a,b=[json.loads((STAGE/name).read_bytes()) for name in proofs]
    if a!=b or a['tests']!=17 or a['failures'] or not a['price_projection_exact'] or not a['current_cache_drops_flow']:
        raise ValueError('full_proof_parity')
    report='successor_aggressor_flow_review_20261012.md'
    names=proofs+[report,'research_lab/cpc_successor_v1/aggressor_flow_v1.py',
        'research_lab/cpc_successor_v1/public_5m_flow_adapter_v1.py',
        'tools/test_successor_aggressor_flow.py','tools/run_successor_aggressor_flow_stage.py',
        'tools/publish_successor_aggressor_flow_contract.py']
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/aggressor_flow_contract_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    manifest=(json.dumps(dict(files=hashes,live_pins=expected,runtime_authority='NONE',
        live_ingestion_changed=False,economic_cure='OPEN'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=manifest:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(manifest)
    for name,pin in hashes.items():
        if sha(pack/name)!=pin:raise ValueError('packet_verify')
    for name in proofs+[report]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    if any(sha(ROOT/name)!=pin for name,pin in expected.items()):raise ValueError('source_changed')
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        path=Path('/tmp/successor_full_docs')/dest;path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,path)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
