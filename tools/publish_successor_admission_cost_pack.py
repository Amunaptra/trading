"""Seal a cold fee-accounting result; update backed-up ops notes only."""
import json
from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import immutable_copy,sha
from tools.publish_successor_full_docs import main as publish_docs


def risk_weighting():
    result='successor_full519_risk_weighting_20261016_v1.json'
    local='successor_full519_risk_weighting_20261016_local_v1.json'
    report='successor_full519_risk_weighting_review_20261016.md'
    r=json.loads((STAGE/result).read_bytes())
    if r!=json.loads((STAGE/local).read_bytes()) or r['groups']['ALL']['count']!=519:raise ValueError('full519_local_nas_parity')
    names=[result,local,report,'successor_current_loss_delta_20261016_v1.json',
           'successor_same_asof_risk_204_20261011_v2.json',
           *['tools/'+n+'.py' for n in ('analyze_successor_risk_weighting','test_successor_risk_weighting',
           'analyze_successor_current_loss_delta','successor_entry_cash_identity','publish_successor_admission_cost_pack')]]
    if r['input_sha256']!={'snapshot':sha(STAGE/names[3]),'baseline':sha(STAGE/names[4])}:raise ValueError('full519_input_identity')
    if r['implementation_sha256']!=sha(STAGE/names[5]):raise ValueError('full519_implementation_hash')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-16/full519_risk_weighting_pack_v1'
    for name in names:immutable_copy(STAGE/name,pack/name)
    body=json.dumps(dict(files={n:sha(STAGE/n) for n in names},tests_each_host=4,
        full_parsed_parity=True,financial_writes=0,runtime_changes=0,
        executable_resizing_counterfactual=False,economic_repair_proved=False),sort_keys=True,indent=2)+'\n'
    target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=body:raise ValueError('immutable_manifest_collision')
    else:
        with target.open('x') as f:f.write(body)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    text=(STAGE/report).read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if text.count(begin)!=1 or text.count(end)!=1:raise ValueError('single_ops_section')
        out=Path('/tmp/successor_full_docs')/dest;out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(text.split(begin)[1].split(end)[0].strip()+'\n')
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


def context_reconstruction():
    result='successor_executed_context_reconstruction_20261016_v1.json'
    report='successor_executed_context_review_20261016.md'
    r=json.loads((STAGE/result).read_bytes())
    if sha(STAGE/result)!='a9cc21f94f6ecac421da939edee26436a639fe2a8f5945099372a1ab1dda5605':raise ValueError('frozen_context_result')
    if (len(r['rows'])!=63 or any(not x['context_rebuilt'] or not x['regime_context_equal'] or x['native_differences'] for x in r['rows'])
            or r['source_sha256']!=sha(STAGE/'successor_cost_followup_sources_20261016_v2.json')):raise ValueError('complete_context_comparison')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-16/context_reconstruction63_pack_v1'
    files={n:STAGE/n for n in (result,report,'tools/probe_successor_original_context_readiness.py',
          'tools/test_successor_executed_context_cases.py','tools/publish_successor_admission_cost_pack.py')}
    for name,h in r['context_implementation_hashes'].items():
        if sha(ROOT/name)!=h:raise ValueError('context_core_drift:'+name)
        files[name]=ROOT/name
    if r['implementation_sha256']!=sha(STAGE/'tools/probe_successor_original_context_readiness.py'):raise ValueError('context_probe_hash')
    for name,source in files.items():immutable_copy(source,pack/name)
    body=json.dumps(dict(files={n:sha(p) for n,p in files.items()},tests_each_host=19,
        original_source_sha256=r['source_sha256'],original_cache_snapshot_recovered=False,
        economic_repair_proved=False,financial_writes=0,runtime_changes=0),sort_keys=True,indent=2)+'\n'
    target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=body:raise ValueError('immutable_manifest_collision')
    else:
        with target.open('x') as f:f.write(body)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    text=(STAGE/report).read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if text.count(begin)!=1 or text.count(end)!=1:raise ValueError('single_ops_section')
        out=Path('/tmp/successor_full_docs')/dest;out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(text.split(begin)[1].split(end)[0].strip()+'\n')
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


def source_contract():
    result='successor_source_order_contract_20261016_v2.json'
    local='successor_source_order_contract_20261016_local_v2.json'
    r=json.loads((STAGE/result).read_bytes())
    if r!=json.loads((STAGE/local).read_bytes()) or r['count']!=63 or r['errors']!=0:raise ValueError('complete_local_nas_contract_parity')
    names=[result,local,'successor_cost_followup_sources_20261016_v1.json',
           'successor_cost_followup_sources_20261016_v2.json.gz',
           'successor_source_order_contract_review_20261016.md',
           *['tools/'+n+'.py' for n in ('audit_successor_source_order_contract','test_successor_source_order_contract',
           'capture_successor_joint_sources','test_successor_joint_sources','run_successor_joint_cash_stage',
           'publish_successor_admission_cost_pack')]]
    import gzip
    source=json.loads((STAGE/'successor_cost_followup_sources_20261016_v2.json').read_bytes())
    if source['positive_locator_parent_sha256']!=sha(STAGE/names[2]):raise ValueError('positive_pointer_parent')
    if gzip.decompress((STAGE/names[3]).read_bytes())!=(STAGE/'successor_cost_followup_sources_20261016_v2.json').read_bytes():raise ValueError('compressed_source_identity')
    dependencies={'source':STAGE/'successor_cost_followup_sources_20261016_v2.json',
                  'snapshot':STAGE/'successor_current_loss_delta_20261016_v1.json',
                  'review':STAGE/'successor_current_cash_execution_20261016_v1.json',
                  'policy':ROOT/'research_lab/config/cpc_successor_entry_window_v2.json'}
    if any(sha(p)!=r['input_sha256'][k] for k,p in dependencies.items()):raise ValueError('contract_input_identity')
    if sha(STAGE/'tools/audit_successor_source_order_contract.py')!=r['implementation_sha256']:raise ValueError('auditor_hash')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-16/source_contract63_pack_v1'
    for name in names:immutable_copy(STAGE/name,pack/name)
    manifest=dict(files={n:sha(STAGE/n) for n in names},dependencies={str(p):sha(p) for p in dependencies.values()},
                  tests_each_host=13,full_parsed_parity=True,financial_writes=0,runtime_changes=0,economic_repair_proved=False)
    body=json.dumps(manifest,sort_keys=True,indent=2)+'\n';target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=body:raise ValueError('immutable_manifest_collision')
    else:
        with target.open('x') as f:f.write(body)
    report=names[4];immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    text=(STAGE/report).read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if text.count(begin)!=1 or text.count(end)!=1:raise ValueError('single_ops_section')
        out=Path('/tmp/successor_full_docs')/dest;out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(text.split(begin)[1].split(end)[0].strip()+'\n')
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


def main():
    if sys.argv[1:]==['--risk-weighting']:return risk_weighting()
    if sys.argv[1:]==['--context-reconstruction']:return context_reconstruction()
    if sys.argv[1:]==['--source-contract']:return source_contract()
    result='successor_admission_cost_reconciliation_20261016_v1.json'
    local='successor_admission_cost_reconciliation_20261016_local_v1.json'
    r=json.loads((STAGE/result).read_bytes())
    if r!=json.loads((STAGE/local).read_bytes()):raise ValueError('local_nas_parity')
    names=['successor_current_loss_delta_20261016_v1.json',
           'successor_current_cash_execution_20261016_v1.json',result,local,
           'successor_admission_cost_review_20261016.md',
           'tools/analyze_successor_admission_cost_reconciliation.py',
           'tools/test_successor_admission_cost_reconciliation.py',
           'tools/analyze_successor_latest_cash_execution.py',
           'tools/test_successor_latest_cash_execution.py',
           'tools/publish_successor_admission_cost_pack.py']
    if r['input_sha256']['snapshot']!=sha(STAGE/names[0]) or r['input_sha256']['review']!=sha(STAGE/names[1]):raise ValueError('parent_hash')
    if r['implementation_sha256']!=sha(STAGE/names[5]):raise ValueError('implementation_hash')
    native='research_lab/cpc_successor_v1/entry_window_v2.py'
    if sha(ROOT/native)!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':raise ValueError('native_drift')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-16/admission_cost_pack_v1'
    for name in names:immutable_copy(STAGE/name,pack/name)
    body=json.dumps(dict(files={n:sha(STAGE/n) for n in names},tests_each_host=19,
        full_result_parity=True,runtime_changes=0,financial_writes=0,exchange_requests=0,
        economic_repair_proved=False),sort_keys=True,indent=2)+'\n'
    target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=body:raise ValueError('immutable_manifest_collision')
    else:
        with target.open('x') as f:f.write(body)
    report=names[4];immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    text=(STAGE/report).read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if text.count(begin)!=1 or text.count(end)!=1:raise ValueError('single_ops_section')
        out=Path('/tmp/successor_full_docs')/dest;out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(text.split(begin)[1].split(end)[0].strip()+'\n')
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
