"""Immutable research evidence and backed-up operating-note publication only."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/weekly_relative_strength_20261016')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_new(source,target):
    body=source.read_bytes()
    if target.exists():
        if target.read_bytes()!=body:raise ValueError('immutable_collision:'+str(target))
        return
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as stream:stream.write(body)


def main():
    inv='weekly_relative_strength_inventory_20261016_v2.json'
    cov='weekly_relative_strength_coverage_20261016_v2.json'
    raw='weekly_relative_strength_raw_points_20261016_v2.json'
    taxonomy='weekly_relative_strength_instrument_types_20261016_v1.json'
    report='weekly_relative_strength_coverage_review_20261016.md'
    r=json.loads((STAGE/cov).read_bytes());old=json.loads((STAGE/cov.replace('v2','v1')).read_bytes())
    if r['weeks']!=old['weeks'] or r['file_content_sha256']!=old['file_content_sha256']:raise ValueError('full_v1_v2_parity')
    if r['inventory_sha256']!=sha(STAGE/inv):raise ValueError('inventory_identity')
    rr=json.loads((STAGE/raw).read_bytes())
    if rr['coverage_sha256']!=sha(STAGE/cov) or any(s['mismatched_field_indexes'] for p in rr['points'] for s in p['sources']):raise ValueError('raw_reconciliation')
    names=[inv,cov,raw,taxonomy,report,'weekly_relative_strength_coverage_20261016_v1.json',
     'weekly_relative_strength_raw_points_20261016_v1.json',
     *[n+'.py' for n in ['inventory_weekly_relative_strength_inputs','audit_weekly_relative_strength_coverage',
     'reconcile_weekly_relative_strength_raw_points','audit_weekly_relative_strength_instrument_types',
     'test_weekly_relative_strength_inventory','test_weekly_relative_strength_selection',
     'test_weekly_relative_strength_raw_points','test_weekly_relative_strength_parquet_union',
     'publish_weekly_relative_strength_coverage']]]
    files={n:STAGE/n for n in names}
    for module,result in [('audit_weekly_relative_strength_coverage',cov),('reconcile_weekly_relative_strength_raw_points',raw),
                          ('inventory_weekly_relative_strength_inputs',inv),('audit_weekly_relative_strength_instrument_types',taxonomy)]:
        data=json.loads((STAGE/result).read_bytes())
        if data['implementation_sha256']!=sha(STAGE/(module+'.py')):raise ValueError('implementation_identity:'+module)
    for module,result in [('audit_weekly_relative_strength_coverage','weekly_relative_strength_coverage_20261016_v1.json'),
                          ('reconcile_weekly_relative_strength_raw_points','weekly_relative_strength_raw_points_20261016_v1.json')]:
        source=STAGE/'test_overlay/tools'/(module+'.py')
        if sha(source)!=json.loads((STAGE/result).read_bytes())['implementation_sha256']:raise ValueError('superseded_implementation_identity')
        files['superseded_reader_v1/'+module+'.py']=source
    pack=ROOT/'data_lake/research/weekly_relative_strength_v1/coverage_20261016'
    for name,source in files.items():copy_new(source,pack/name)
    manifest=pack/'manifest.json'
    body=json.dumps(dict(files={n:sha(p) for n,p in files.items()},tests_nas=18,tests_windows=10,
                         financial_writes=0,runtime_changes=0,economic_repair_proved=False),sort_keys=True,indent=2)+'\n'
    if manifest.exists():
        if manifest.read_text()!=body:raise ValueError('manifest_collision')
    else:
        with manifest.open('x') as stream:stream.write(body)
    copy_new(STAGE/report,ROOT/'research_lab/reports'/report)
    text=(STAGE/report).read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if text.count(begin)!=1 or text.count(end)!=1:raise ValueError('single_ops_section')
        target=Path('/tmp/successor_full_docs')/dest
        target.write_text('# Research update\n\n'+text.split(begin)[1].split(end)[0].strip()+'\n')
    sys.path.insert(0,str(ROOT));from tools.publish_successor_full_docs import main as publish
    sys.argv=['publish','--ops-only'];publish();print('sealed='+str(pack))


if __name__=='__main__':main()
