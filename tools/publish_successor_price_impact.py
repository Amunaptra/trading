"""Immutable research publication and backed-up operational section merge only."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs
from tools.verify_successor_price_impact import verify
from tools.analyze_successor_price_impact import FLOW_SHA

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    native_sha='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    result_name='successor_price_impact_20261012_v1.json'
    contract='successor_price_impact_contract_20261012.md'
    report='successor_price_impact_review_20261012_v2.md'
    proof_name='successor_price_impact_local_replay_20261012_v2.json'
    flow='successor_historical_aggressor_flow_20261011_v1.json'
    if sha(native)!=native_sha or sha(STAGE/flow)!=FLOW_SHA:raise ValueError('source_drift')
    if sha(STAGE/result_name)!='91ecef255de2de8feef09cbba732d2ad96ea87e68df8e7fad04f70db158434f8':
        raise ValueError('result_drift')
    if sha(STAGE/proof_name)!='56f3642a76e501e56e81d529e4d6e1fd4dc10ee34b686d7b9da602bc38a4f4b6':
        raise ValueError('local_proof_pin')
    local=json.loads((STAGE/proof_name).read_bytes())
    if (local['rows']!=6401 or local['all_arithmetic_within_declared_precision'] is not True
            or local['result_sha256']!=sha(STAGE/result_name)
            or local['raw_archives_independently_replayed'] is not False
            or local['max_absolute_difference']>1e-11):raise ValueError('local_proof_missing_or_invalid')
    r=json.loads((STAGE/result_name).read_bytes());verify(r,json.loads((STAGE/flow).read_bytes()))
    if (r['implementation_sha256']!=sha(STAGE/'tools/analyze_successor_price_impact.py')
            or r['contract_sha256']!=sha(STAGE/contract)):raise ValueError('provenance')
    names=(result_name,contract,report,proof_name,flow,'tools/analyze_successor_price_impact.py',
        'tools/test_successor_price_impact.py','tools/verify_successor_price_impact.py',
        'tools/test_successor_price_impact_verifier.py',
        'tools/run_successor_price_impact_stage.py','tools/analyze_successor_historical_aggressor_flow.py',
        'tools/analyze_successor_historical_price_layer.py')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/price_impact_pack_v2'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=native_sha,runtime_authority='NONE',
        economic_cure='OPEN',model_promoted=False),sort_keys=True,indent=2)+'\n').encode()
    manifest=pack/'manifest.json'
    if manifest.exists():
        if manifest.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as out:out.write(payload)
    for n in names:
        if sha(pack/n)!=hashes[n]:raise ValueError('packet_mismatch')
    for n in (result_name,contract,report,proof_name):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=native_sha:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
