"""Seal the single fixed research diagnostic, never deploy a trading source."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/weekly_relative_strength_20261016')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_new(source,target):
    body=source.read_bytes()
    if target.exists():
        if target.read_bytes()!=body:raise ValueError('immutable_collision:'+str(target))
        return
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as stream:stream.write(body)


def main():
    plan='weekly_relative_strength_acquisition_plan_20261016_v1.json'
    acq='weekly_relative_strength_acquisition_20261016_v1.json'
    result='weekly_relative_strength_official_measurement_20261016_v3.json'
    verification='weekly_relative_strength_decimal_verification_20261016_v1.json'
    report='weekly_relative_strength_official_review_20261016.md'
    p=json.loads((STAGE/plan).read_bytes());a=json.loads((STAGE/acq).read_bytes())
    r=json.loads((STAGE/result).read_bytes());v=json.loads((STAGE/verification).read_bytes())
    if a['state']!='COMPLETE' or len(a['files'])!=p['task_count'] or a['cdn_requests']>p['max_cdn_requests']:raise ValueError('full_bounded_acquisition')
    if v['status']!='DECIMAL_CASH_AND_FROZEN_MEMBERSHIP_VERIFIED' or v['result_sha256']!=sha(STAGE/result):raise ValueError('independent_cash_identity')
    if r['input_sha256']['acquisition']!=sha(STAGE/acq) or r['input_sha256']['plan']!=sha(STAGE/plan):raise ValueError('diagnostic_input_identity')
    repair='weekly_relative_strength_formation_repair_20261016_v1.json'
    replay=json.loads((STAGE/repair).read_bytes())
    if r['input_sha256'].get('formation_repair')!=sha(STAGE/repair) or not replay['all_selections_equal'] or not replay['all_eligibility_counts_equal']:raise ValueError('formation_repair_identity')
    if replay['implementation_sha256']!=sha(STAGE/'repair_weekly_relative_strength_formation.py'):raise ValueError('repair_implementation_identity')
    for version in ['v1','v2']:
        old=json.loads((STAGE/('weekly_relative_strength_official_measurement_20261016_'+version+'.json')).read_bytes())
        if old['implementation_sha256']!=sha(STAGE/('measure_weekly_relative_strength_official_superseded_'+version+'.py')):raise ValueError('superseded_reader_identity')
    for data,module in [(p,'plan_weekly_relative_strength_acquisition'),(a,'acquire_weekly_relative_strength_archives'),
                        (r,'measure_weekly_relative_strength_official'),(v,'verify_weekly_relative_strength_cash')]:
        if data['implementation_sha256']!=sha(STAGE/(module+'.py')):raise ValueError('implementation_identity:'+module)
    archives={}
    for item in a['files'].values():
        path=Path(item['path'])
        if item['status']!='VERIFIED' or not path.resolve().is_relative_to(ROOT/'data_lake') or sha(path)!=item['sha256']:raise ValueError('durable_archive_identity')
        archives[str(path.relative_to(ROOT))]=item['sha256']
    if sum(item['bytes'] for item in a['files'].values())>p['max_total_bytes']:raise ValueError('byte_budget')
    names=[plan,acq,result,verification,report,repair,'weekly_relative_strength_coverage_20261016_v2.json',
        'weekly_relative_strength_official_measurement_20261016_v1.json','weekly_relative_strength_official_measurement_20261016_v2.json',
        'measure_weekly_relative_strength_official_superseded_v1.py','measure_weekly_relative_strength_official_superseded_v2.py',
        'legacy_update_recent_klines_api_20261016.py','WeeklyRelativeStrengthSourceRepairV1.md',
        'WeeklyRelativeStrengthAcquisitionProtocolV1.md','WeeklyRelativeStrengthMeasurementProtocolV1.md',
        *[module+'.py' for module in ['plan_weekly_relative_strength_acquisition','acquire_weekly_relative_strength_archives',
         'measure_weekly_relative_strength_official','verify_weekly_relative_strength_cash','repair_weekly_relative_strength_formation',
         'test_weekly_relative_strength_acquisition_plan','test_weekly_relative_strength_archive_acquisition',
         'test_weekly_relative_strength_measurement','publish_weekly_relative_strength_official']]]
    names+=['inventory_weekly_relative_strength_inputs.py','audit_weekly_relative_strength_coverage.py',
            'reconcile_weekly_relative_strength_raw_points.py']
    files={n:STAGE/n for n in names}
    for name,digest in [('acquire_official_funding.py','4b4535f98100e542536d1d530abdd3c0a6b1f0b25f84b2431391217a77bf3808'),
                        ('models.py','eb4d49157f2cedf9ea4d268fd05cfe1b038671d151ae254351b6b7cc8c8b1582')]:
        source=ROOT/'research_lab/alpha_program_v1'/name
        if sha(source)!=digest:raise ValueError('shared_parser_identity')
        files['dependencies/'+name]=source
    pack=ROOT/'data_lake/research/weekly_relative_strength_v1/official_measurement_20261016_v1'
    for name,source in files.items():copy_new(source,pack/name)
    manifest=pack/'manifest.json'
    text=json.dumps(dict(files={n:sha(source) for n,source in files.items()},archive_files=archives,
        tests_each_host=21,financial_writes=0,runtime_changes=0,economic_repair_proved=False),sort_keys=True,indent=2)+'\n'
    if manifest.exists():
        if manifest.read_text()!=text:raise ValueError('manifest_collision')
    else:
        with manifest.open('x') as stream:stream.write(text)
    copy_new(STAGE/report,ROOT/'research_lab/reports'/report)
    for name in ['WeeklyRelativeStrengthAcquisitionProtocolV1.md','WeeklyRelativeStrengthMeasurementProtocolV1.md']:
        copy_new(STAGE/name,ROOT/'docs/arch/strategy_acquisition_v1'/name)
    report_text=(STAGE/report).read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if report_text.count(begin)!=1 or report_text.count(end)!=1:raise ValueError('single_ops_section')
        (Path('/tmp/successor_full_docs')/dest).write_text('# Research update\n\n'+report_text.split(begin)[1].split(end)[0].strip()+'\n')
    sys.path.insert(0,str(ROOT));from tools.publish_successor_full_docs import main as publish
    sys.argv=['publish','--ops-only'];publish();print('sealed='+str(pack))


if __name__=='__main__':main()
