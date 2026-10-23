"""Publish rejected cold evidence only after pinned independent local replay."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs
from tools.verify_successor_price_impact_value import compare

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    native_pin='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    result='successor_price_impact_value_20261012_v1.json'
    local='successor_price_impact_value_20261012_local_v1.json'
    proof='successor_price_impact_value_replay_20261012_v1.json'
    contract='successor_price_impact_value_contract_20261012.md'
    report='successor_price_impact_value_review_20261012.md'
    pins={result:'568af5ea7a9894226373d6bbd27459013d680f96710ea5dac8daea996c9d5d41',
        local:'679e90d70e249c89b216f72a022c660142735c90a87dbf8434e3e6ecf9de8ccb',
        proof:'f92359a9f0415a5e0cd2daf93715227a7cc0cf341b73e2c9325c482c7820202e',
        'successor_historical_aggressor_flow_20261011_v1.json':'3e269fc086d381b531876ec231ad27379630f88dec2110704de112dc8e5c1eba',
        'successor_uncapped_tail_20261011_v1.json':'3f55a0f37cb438040d6ddb57cf9dc90798499d548bd6ca5f9052a2f08990b879',
        'successor_price_impact_20261012_v1.json':'91ecef255de2de8feef09cbba732d2ad96ea87e68df8e7fad04f70db158434f8'}
    if sha(native)!=native_pin:raise ValueError('native_drift')
    for n,p in pins.items():
        if sha(STAGE/n)!=p:raise ValueError('pin:'+n)
    a=json.loads((STAGE/result).read_bytes());b=json.loads((STAGE/local).read_bytes())
    replay=compare(a,b);saved=json.loads((STAGE/proof).read_bytes())
    if any(saved[k]!=v for k,v in replay.items()):raise ValueError('local_replay_proof')
    if a['contract_sha256']!=sha(STAGE/contract) or a['implementation_sha256']!=sha(STAGE/'tools/diagnose_successor_price_impact_value.py'):
        raise ValueError('implementation_or_contract')
    names=(*pins,contract,report,'tools/diagnose_successor_price_impact_value.py',
        'tools/test_successor_price_impact_value.py','tools/verify_successor_price_impact_value.py',
        'tools/test_successor_price_impact_value_verifier.py',
        'tools/diagnose_successor_conditional_flow_value.py','tools/analyze_successor_flow_tail_join.py')
    hashes={n:sha(STAGE/n) for n in names}
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/price_impact_value_pack_v1'
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=native_pin,runtime_authority='NONE',
        economic_cure='OPEN',model_promoted=False),sort_keys=True,indent=2)+'\n').encode()
    manifest=pack/'manifest.json'
    if manifest.exists():
        if manifest.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as out:out.write(payload)
    for n in names:
        if sha(pack/n)!=hashes[n]:raise ValueError('packet_mismatch')
    for n in (result,contract,report,proof):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=native_pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
