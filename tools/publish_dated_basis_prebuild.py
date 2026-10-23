"""Publish metadata-only evidence and a pending scope draft, never a strategy."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/dated_basis_prebuild_20261016')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy_new(source,target):
    raw=source.read_bytes()
    if target.exists():
        if target.read_bytes()!=raw:
            raise ValueError('immutable_collision:'+str(target))
    else:
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as out:
            out.write(raw)


def main():
    report='dated_basis_scope_readiness_20261016.md';draft='DatedSpotBasisScopeDecisionDraftV1.md'
    inventory='dated_basis_catalog_inventory_20261016_v1.json'
    demo='dated_demo_metadata_fallback_20261016_v1.json'
    i=json.loads((STAGE/inventory).read_bytes());d=json.loads((STAGE/demo).read_bytes())
    if i['implementation_sha256']!=sha(STAGE/'tools/inventory_dated_basis_sources.py'):
        raise ValueError('inventory_implementation')
    if d['implementation_sha256']!=sha(STAGE/'probe_dated_demo_catalog_child.py') or d['http_status']!=200:
        raise ValueError('demo_observation_identity')
    if d['cli_failure_evidence_sha256']!=sha(STAGE/'demo_metadata_probe_v1.json') or d['payload_sha256']!=sha(STAGE/'dated_demo_exchange_info_payload_20261016_v1.json'):
        raise ValueError('demo_input_chain')
    cli=json.loads((STAGE/'demo_metadata_probe_v1.json').read_bytes())
    if cli['implementation_sha256']!=sha(STAGE/'tools/probe_dated_demo_catalog.py'):
        raise ValueError('cli_implementation')
    files={n:STAGE/n for n in [report,draft,inventory,demo,'demo_metadata_probe_v1.json',
        'dated_demo_exchange_info_payload_20261016_v1.json','probe_dated_demo_catalog_child.py','publish_dated_basis_prebuild.py']}
    for row in i['rows']:
        if sha(STAGE/row['raw_name'])!=row['raw_sha256'] or not row['complete']:
            raise ValueError('catalog_hash_or_truncation')
        files[row['raw_name']]=STAGE/row['raw_name']
    for n in ['inventory_dated_basis_sources','probe_dated_demo_catalog','test_dated_basis_catalog','test_dated_demo_catalog']:
        files['tools/'+n+'.py']=STAGE/'tools'/(n+'.py')
    signal=ROOT/'research_lab/cpc_successor_v1/signal_plan_v2.py'
    if sha(signal)!='04fbfbe4510ae864a2359395874b74d0284f68401cf814392da9b53fe0866ac6':
        raise ValueError('inspected_single_leg_contract_drift')
    files['existing_single_leg_signal_plan_v2.py']=signal
    pack=ROOT/'data_lake/research/dated_basis_prebuild_20261016_v1'
    for n,p in files.items():
        copy_new(p,pack/n)
    body=json.dumps(dict(files={n:sha(p) for n,p in files.items()},tests_each_host=6,
        status='OPERATOR_SCOPE_DECISION_PENDING',prices_or_returns_read=False,
        approved_new_engine=False,account_permissions_verified=False,
        live_changes=0,financial_writes=0),sort_keys=True,indent=2)+'\n'
    pending=STAGE/'manifest.json'
    if pending.exists() and pending.read_text()!=body:
        raise ValueError('manifest_collision')
    if not pending.exists():
        with pending.open('x') as out:
            out.write(body)
    copy_new(pending,pack/'manifest.json');copy_new(STAGE/report,ROOT/'research_lab/reports'/report)
    copy_new(STAGE/draft,ROOT/'docs/arch/strategy_acquisition_v1'/draft)
    text=(STAGE/report).read_text()
    for tag,name in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin,end='<!-- OPS_'+tag+'_BEGIN -->','<!-- OPS_'+tag+'_END -->'
        if text.count(begin)!=1 or text.count(end)!=1:
            raise ValueError('single_ops_section')
        (Path('/tmp/successor_full_docs')/name).write_text('# Research update\n\n'+text.split(begin)[1].split(end)[0].strip()+'\n')
    sys.path.insert(0,str(ROOT))
    from tools.publish_successor_full_docs import main as publish
    sys.argv=['publish','--ops-only'];publish();print('sealed='+str(pack))


if __name__=='__main__':
    main()
