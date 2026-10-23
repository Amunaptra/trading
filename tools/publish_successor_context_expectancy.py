"""Seal independent-source cold research, never install its module live."""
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
    native_pin='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native)!=native_pin:raise ValueError('native_drift')
    dataset=STAGE/'context_expectancy_dataset_20261012_v1';result='successor_context_expectancy_model_20261012_v1.json'
    if sha(dataset/'manifest.json')!='a55f23fd2b588e5ddd40dbdcaa5190e72c031e89385946c2de151448e48fa098':raise ValueError('dataset_manifest_pin')
    if sha(STAGE/result)!='49e160dea4b2e5a0e361e399b20668a897ee9f29219932ab09a89115be4fc817':raise ValueError('model_result_pin')
    contract='successor_context_expectancy_contract_20261012.md'
    if sha(STAGE/contract)!='d26e862289f4f0032528c5568c6b1e5eb398386da36f8d733a1a0d576bddc1ac':raise ValueError('contract_pin')
    source='research_lab/cpc_successor_v1/context_expectancy_v1.py'
    if sha(STAGE/source)!='d132ed7e61e33921c01dfffbc1b422ae195b07c0600689e68a1b5dfb469651fd':raise ValueError('source_pin')
    proof='successor_context_expectancy_verified_20261012_v1.json';v=json.loads((STAGE/proof).read_bytes())
    if v['verification']!='PASS' or v['arms']!=143220 or v['predictions']!=117600 or len(v['models'])!=8 or v['result_sha256']!=sha(STAGE/result):
        raise ValueError('verification_scope')
    names=[result,proof,contract,source,'successor_context_expectancy_review_20261012.md',
        'successor_context_expectancy_synopsis_20261012_v1.json',
        'tools/build_successor_context_expectancy_dataset.py','tools/model_successor_context_expectancy.py',
        'tools/run_successor_context_expectancy_stage.py','tools/test_successor_context_expectancy.py',
        'tools/test_successor_context_expectancy_model.py','tools/verify_successor_context_expectancy.py',
        'tools/summarize_successor_context_expectancy.py','tools/publish_successor_context_expectancy.py']
    paths={n:STAGE/n for n in names};paths['dataset/manifest.json']=dataset/'manifest.json'
    manifest=json.loads((dataset/'manifest.json').read_bytes())
    if not manifest['complete'] or len(manifest['files'])!=10:raise ValueError('dataset_scope')
    for item in manifest['files']:
        path=dataset/(item['symbol']+'.json')
        if sha(path)!=item['sha256']:raise ValueError('dataset_file_pin')
        paths['dataset/'+path.name]=path
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/context_expectancy_pack_v1'
    hashes={n:sha(p) for n,p in paths.items()}
    for n,p in paths.items():immutable_copy(p,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=native_pin,runtime_authority='NONE',economic_cure='OPEN',promotion='REJECTED'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n,h in hashes.items():
        if sha(pack/n)!=h:raise ValueError('packet_verify')
    for n in (proof,contract,'successor_context_expectancy_review_20261012.md','successor_context_expectancy_synopsis_20261012_v1.json'):
        immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=native_pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
