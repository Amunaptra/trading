"""Seal actual financial forensics; never deploy an admission rule."""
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
    cash='successor_latest_cash_execution_20261013_v1.json';local='successor_latest_cash_execution_20261013_local_v1.json'
    if sha(STAGE/cash)!='69f889c4886807bb4ee3ea13e13d0ce821bec193cbdb a91efab323cdeb220f7f'.replace(' ',''):
        raise ValueError('cash_result_pin')
    result=json.loads((STAGE/cash).read_bytes())
    if result!=json.loads((STAGE/local).read_bytes()):raise ValueError('full_parsed_platform_mismatch')
    if result['actual_new_count']!=56 or result['statistics']['ALL']['exact_order_cash_gross_matches']!=56 or not result['all_prior_cash_unchanged']:
        raise ValueError('all_actual_scope')
    cluster='successor_short_cluster_analysis_20261013_v1.json'
    clusterlocal='successor_short_cluster_analysis_20261013_local_v1.json'
    if sha(STAGE/cluster)!='f75d68a3f1c81b9f9fb92141f8b65ff6490ba6b4026851b8f1df30c80b9b390c' or (STAGE/cluster).read_bytes()!=(STAGE/clusterlocal).read_bytes():
        raise ValueError('cluster_platform_pin')
    cr=json.loads((STAGE/cluster).read_bytes())
    if cr['actual_stops']!=7 or cr['economic_cure'] or cr['source_directions_or_new_filters_changed']:
        raise ValueError('cluster_boundary')
    parent='successor_short_cluster_sources_20261013_v1.json'
    if sha(STAGE/parent)!=cr['source_sha256']:raise ValueError('source_capture_drift')
    enriched=json.loads((STAGE/'successor_short_cluster_sources_20261013_v2.json').read_bytes())
    if enriched['parent_capture_sha256']!=sha(STAGE/parent) or enriched['enrichment_reads']!=7:
        raise ValueError('pointer_enrichment_parent')
    import hashlib
    for r in enriched['sources']:
        event=r['original_pattern_event']
        encoded=json.dumps(event,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
        if hashlib.sha256(encoded).hexdigest()!=r['pointer']['record_sha256']:raise ValueError('enriched_original_event_hash')
    if result['implementation_sha256']!=sha(STAGE/'tools/analyze_successor_latest_cash_execution.py') or cr['implementation_sha256']!=sha(STAGE/'tools/analyze_successor_short_cluster.py'):
        raise ValueError('tested_implementation_drift')
    review='successor_latest_cash_and_short_cluster_review_20261013.md'
    names=[cash,local,cluster,clusterlocal,parent,'successor_short_cluster_sources_20261013_v2.json',review,
        'successor_current_loss_delta_20261013T1332_v1.json','successor_current_cash_refresh_20261013T1332_v1.json']
    for role,name in [('current','successor_current_loss_delta_20261013T1332_v1.json'),('prior','successor_current_loss_delta_20261013T0318_v1.json'),
        ('baseline','successor_same_asof_risk_204_20261011_v2.json')]:
        if sha(STAGE/name)!=result['input_sha256'][role]:raise ValueError('input_pin')
        if name not in names:names.append(name)
    names += ['tools/'+n for n in ('analyze_successor_latest_cash_execution.py','test_successor_latest_cash_execution.py',
        'run_successor_latest_cash_stage.py','analyze_successor_short_cluster.py','test_successor_short_cluster.py',
        'capture_successor_short_cluster_sources.py','enrich_successor_cluster_original_events.py',
        'publish_successor_latest_cash_cluster.py','successor_entry_cash_identity.py','analyze_successor_current_loss_delta.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/latest_cash_and_short_cluster_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=native,runtime_authority='NONE',financial_changes=0,
        economic_cure='OPEN',current_exchange_protection_verified=False,selected_records_not_full_chain=True),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as f:f.write(payload)
    for n in (cash,cluster,review):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
