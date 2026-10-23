"""Seal rejected cold source probe and merge its operations documentation."""
import json
from pathlib import Path
import shutil
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

def main():
    native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!=native:raise ValueError('native_drift')
    nas='successor_path_probability_20261013_nas_v1.json';local='successor_path_probability_20261013_local_v1.json'
    proof='successor_path_probability_proof_20261013_v1.json';p=json.loads((STAGE/proof).read_bytes())
    if not p['all6401_source_label_and_probability_forecast_replayed'] or not p['all_training_memberships_causal_exact']:
        raise ValueError('verification_required')
    sources={'flow':'successor_historical_aggressor_flow_20261011_v1.json',
        'tail':'successor_uncapped_tail_20261011_v1.json','impact':'successor_price_impact_20261012_v1.json',
        'local':local,'nas':nas}
    for key,name in sources.items():
        if sha(STAGE/name)!=p['input_hashes'][key]:raise ValueError('source_proof_pin')
    n=json.loads((STAGE/nas).read_bytes())
    if n['model_promoted'] or n['economic_validation'] or n['financial_writes'] or n['exchange_requests']:
        raise ValueError('cold_research_only')
    if sha(STAGE/'tools/diagnose_successor_path_probability.py')!=n['implementation_sha256']:
        raise ValueError('implementation_pin')
    contract='successor_path_probability_contract_20261013.md'
    if sha(STAGE/contract)!=n['contract_sha256']:raise ValueError('contract_pin')
    names=[nas,local,proof,contract,'successor_path_probability_review_20261013.md',*list(sources.values())[:3],
        *['tools/'+name for name in ('diagnose_successor_path_probability.py','test_successor_path_probability.py',
        'run_successor_path_probability_stage.py','verify_successor_path_probability.py','publish_successor_path_probability.py',
        'analyze_successor_flow_tail_join.py','diagnose_successor_price_impact_value.py',
        'diagnose_successor_conditional_flow_value.py','analyze_successor_historical_price_layer.py')]]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/path_probability_pack_v1'
    hashes={name:sha(STAGE/name) for name in names}
    for name in names:immutable_copy(STAGE/name,pack/name)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,economic_cure='OPEN',source_probe='REJECTED',
        runtime_authority='NONE'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for name in names[:5]:immutable_copy(pack/name,ROOT/'research_lab/reports'/name)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
                     ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))

if __name__=='__main__':main()
