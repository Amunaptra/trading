"""Seal read-only cash/clock evidence, then back up and merge ops sections."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_cash_contract_20261016')
OLD = Path('/tmp/successor_impulse_origin_20261010')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_new(source, target):
    data = source.read_bytes()
    if target.exists():
        if target.read_bytes() != data:
            raise ValueError('immutable_collision:'+str(target))
    else:
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as out:
            out.write(data)


def main():
    report = 'successor_fresh28_cash_and_agt_review_20261016.md'
    result_name = 'successor_fresh_closure_attribution_20261016T1350_v2.json'
    data = json.loads((STAGE/result_name).read_bytes())
    inputs = dict(snapshot=OLD/'successor_current_loss_delta_20261016T1350_v1.json',
                  previous=OLD/'successor_current_loss_delta_20261016_v1.json',
                  baseline=OLD/'successor_same_asof_risk_204_20261011_v2.json')
    if data['input_sha256'] != {k:sha(p) for k,p in inputs.items()}:
        raise ValueError('input_identity')
    if data['fresh_count'] != 28 or data['total_count'] != 547 or data['canonical_parity']['ok'] is not True:
        raise ValueError('frozen_population')
    clock = STAGE/'successor_agt_stop_clock_20261016_v1.json'
    c = json.loads(clock.read_bytes())
    if c['cohort_sha256'] != sha(inputs['snapshot']) or c['implementation_sha256'] != sha(STAGE/'collect_successor_agt_stop_clock.py'):
        raise ValueError('clock_lineage')
    if len(c['rows']) != 2 or not all(r['ok'] and r['complete_grid'] for r in c['rows']):
        raise ValueError('clock_coverage')
    files = {p.name:p for p in inputs.values()}
    for n in [report, result_name, clock.name, 'collect_successor_agt_stop_clock.py',
              'run_successor_cash_contract_stage.py','publish_successor_cash_contract.py']:
        files[n] = STAGE/n
    for n in ['successor_exit_cash_identity','analyze_successor_fresh_closure_attribution',
              'test_successor_exit_cash_identity','test_successor_fresh_closure_attribution']:
        files['tools/'+n+'.py'] = STAGE/'tools'/(n+'.py')
    for n in ['analyze_successor_current_loss_delta','successor_entry_cash_identity','capture_successor_current_loss_delta']:
        files['tools/'+n+'.py'] = OLD/'tools'/(n+'.py')
    pack = ROOT/'data_lake/research/successor_cash_contract_20261016_v1'
    for n,p in files.items():
        copy_new(p,pack/n)
    manifest = dict(files={n:sha(p) for n,p in files.items()},tests_each_host=10,
                    local_nas_full_result_parity=True, independent_powershell_cash_rows=28,
                    historical_orders_not_requeried=True, original_source_replay=False,
                    runtime_changes=0, financial_writes=0, economic_cure='OPEN')
    pending = STAGE/'manifest.json'
    body = json.dumps(manifest,sort_keys=True,indent=2)+'\n'
    if pending.exists() and pending.read_text() != body:
        raise ValueError('manifest_collision')
    if not pending.exists():
        with pending.open('x') as out:
            out.write(body)
    copy_new(pending,pack/'manifest.json')
    copy_new(STAGE/report,ROOT/'research_lab/reports'/report)
    text = (STAGE/report).read_text()
    for tag,name in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        start,end = '<!-- OPS_'+tag+'_BEGIN -->','<!-- OPS_'+tag+'_END -->'
        if text.count(start)!=1 or text.count(end)!=1:
            raise ValueError('single_ops_section')
        (Path('/tmp/successor_full_docs')/name).write_text('# Research update\n\n'+text.split(start)[1].split(end)[0].strip()+'\n')
    sys.path.insert(0,str(ROOT))
    from tools.publish_successor_full_docs import main as publish
    sys.argv=['publish','--ops-only']; publish()
    print('sealed='+str(pack))


if __name__=='__main__':
    main()
