"""Seal original decision pointers and contracts; publish ops notes only."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
OLD=Path('/tmp/successor_impulse_origin_20261010')
STAGE=Path('/tmp/successor_cash_contract_20261016')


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
    source_name='successor_fresh28_sources_20261016_complete_v1.json'
    result_name='successor_fresh28_original_source_review_20261016_v1.json'
    report='successor_original28_decisions_review_20261016.md'
    source=json.loads((STAGE/source_name).read_bytes());result=json.loads((STAGE/result_name).read_bytes())
    parent=ROOT/'data_lake/research/successor_cash_contract_20261016_v1'
    policy=ROOT/'research_lab/config/cpc_successor_entry_window_v2.json'
    inputs=dict(source=STAGE/source_name,snapshot=parent/'successor_current_loss_delta_20261016T1350_v1.json',
                review=parent/'successor_fresh_closure_attribution_20261016T1350_v2.json',policy=policy)
    if result['input_sha256']!={k:sha(p) for k,p in inputs.items()}:
        raise ValueError('input_chain')
    if result['count']!=28 or result['price_contract_errors'] or source['matched']!=28 or source['missing']:
        raise ValueError('complete_original28_required')
    if result['implementation_sha256']!=sha(STAGE/'analyze_successor_fresh28_sources.py') or source['implementation_sha256']!=sha(STAGE/'capture_successor_fresh28_sources.py'):
        raise ValueError('implementation_identity')
    for row in source['rows']:
        pointer=row['pointer'];path=Path(pointer['path'])
        if not path.resolve().is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage') or not 0<pointer['bytes']<=1000000:
            raise ValueError('source_pointer_scope')
        with path.open('rb') as stream:
            stream.seek(pointer['offset']);raw=stream.read(pointer['bytes'])
        event=json.loads(raw);claimed=event.pop('record_sha256')
        digest=hashlib.sha256(json.dumps(event,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
        if digest!=claimed or claimed!=pointer['record_sha256'] or event!=row['original_pattern_event']:
            raise ValueError('positive_pointer_drift')
    files={n:STAGE/n for n in [source_name,result_name,report,
        'successor_fresh28_sources_20261016_positive_v1.json','capture_successor_fresh28_sources.py',
        'analyze_successor_fresh28_sources.py','run_successor_original28_stage.py','publish_successor_original28_sources.py']}
    for n in ['test_successor_fresh28_sources','test_successor_source_order_contract']:
        files['tools/'+n+'.py']=STAGE/'tools'/(n+'.py')
    for n in ['audit_successor_source_order_contract','analyze_successor_eleven_sources',
              'analyze_successor_impulse_origin','analyze_successor_native_source_shape',
              'capture_successor_joint_sources','capture_successor_short_cluster_sources','capture_successor_eleven_sources']:
        files['existing_cold_tools/'+n+'.py']=OLD/'tools'/(n+'.py')
    for n in ['impulse_origin_v3','entry_displacement_v3']:
        files['existing_cold_research/'+n+'.py']=OLD/'research_lab/cpc_successor_v1'/(n+'.py')
    files['original_policy.json']=policy
    files['existing_live_signal_plan_v2.py']=ROOT/'research_lab/cpc_successor_v1/signal_plan_v2.py'
    pack=ROOT/'data_lake/research/successor_original28_sources_20261016_v1'
    for n,p in files.items():
        copy_new(p,pack/n)
    body=json.dumps(dict(files={n:sha(p) for n,p in files.items()},parent_pack=str(parent),
                        parent_manifest_sha256=sha(parent/'manifest.json'),tests_each_host=12,
                        local_nas_full_parsed_parity=True,positive_pointers_revalidated=28,
                        global_hash_chain_verified=False,economic_qualification=False,
                        runtime_changes=0,financial_writes=0),sort_keys=True,indent=2)+'\n'
    pending=STAGE/'original28_manifest.json'
    if pending.exists() and pending.read_text()!=body:
        raise ValueError('manifest_collision')
    if not pending.exists():
        with pending.open('x') as out:
            out.write(body)
    copy_new(pending,pack/'manifest.json');copy_new(STAGE/report,ROOT/'research_lab/reports'/report)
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
