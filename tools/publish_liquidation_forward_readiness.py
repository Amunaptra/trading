"""Seal cold forward-source diagnostics; publish only new docs/ops sections."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/liquidation_forward_readiness_20261016')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def copy_new(source,target):
    body=source.read_bytes()
    if target.exists():
        if target.read_bytes()!=body:raise ValueError('immutable_collision:'+str(target))
        return
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as stream:stream.write(body)


def main():
    coverage='liquidation_forward_coverage_readiness_20261016_v1.json'
    original='liquidation_forward_oi_readiness_20261016_v1.json'
    adapted='liquidation_forward_oi_readiness_20261016_v2.json'
    semantics='liquidation_forward_oi_semantics_20261016_v1.json'
    report='liquidation_forward_readiness_review_20261016.md'
    c=json.loads((STAGE/coverage).read_bytes());a=json.loads((STAGE/adapted).read_bytes());s=json.loads((STAGE/semantics).read_bytes())
    if a['database_sha256']!=sha(STAGE/'oi_target_locators_20261016_v2.sqlite') or a['coverage_readiness_sha256']!=sha(STAGE/coverage):raise ValueError('adapted_input_chain')
    if a['original_database_sha256']!=sha(STAGE/'oi_target_locators_20261016_v1.sqlite') or a['original_summary_sha256']!=sha(STAGE/original):raise ValueError('original_read_model_preserved')
    if s['input_sha256']['index_summary']!=sha(STAGE/adapted) or s['input_sha256']['database']!=a['database_sha256']:raise ValueError('semantic_input_identity')
    if a['invalid_target_records'] or s['invalid_quantity_records']:raise ValueError('unresolved_target_records')
    # Recheck closed-file metadata; do not reread5.4GB just to republish its
    # captured content hashes. All used target payloads were dereferenced.
    o=json.loads((STAGE/original).read_bytes())
    for item in [*o['files'],*[f for kind in ['force','coverage'] for f in c['source_files'][kind]]]:
        stat=(ROOT/item['path']).stat()
        if (stat.st_size,stat.st_mtime_ns)!=(item['bytes'],item['mtime_ns']):raise ValueError('closed_source_metadata_drift')
    names=[coverage,original,adapted,semantics,report,'oi_target_locators_20261016_v1.sqlite',
      'oi_target_locators_20261016_v2.sqlite','legacy_liquidation_capture_8d4bf.py',
      'LiquidationStabilizationMeasurementOwnershipV2.md',
      *[name+'.py' for name in ['profile_liquidation_forward_coverage','index_liquidation_forward_oi_targets',
       'adapt_liquidation_forward_oi_legacy','diagnose_liquidation_forward_oi_semantics',
       'test_liquidation_forward_coverage_profile','test_liquidation_forward_oi_targets',
       'test_liquidation_forward_oi_legacy','test_liquidation_forward_oi_semantics','publish_liquidation_forward_readiness']]]
    for data,module in [(c,'profile_liquidation_forward_coverage'),(o,'index_liquidation_forward_oi_targets'),
                        (a,'adapt_liquidation_forward_oi_legacy'),(s,'diagnose_liquidation_forward_oi_semantics')]:
        if data['implementation_sha256']!=sha(STAGE/(module+'.py')):raise ValueError('implementation_identity:'+module)
    if sha(STAGE/'legacy_liquidation_capture_8d4bf.py')!=a['legacy_producer_sha256']:raise ValueError('legacy_producer_identity')
    files={n:STAGE/n for n in names}
    for name,digest in [('liquidation_bin_aggregator_v1.py','aca4405b630197ffb78fec62134cf6502de944e5a6b95877d6e1074097f6cbca'),
      ('oi_destruction_measurement_v1.py','10e1d65c6f97d1ee448c10558e321e5c4f73fc85d05bf44f3be7f15e1d3b8152')]:
        source=ROOT/'research_lab/alpha_program_v1'/name
        if sha(source)!=digest:raise ValueError('inspected_existing_source_drift')
        files['existing_source_evidence/'+name]=source
    pack=ROOT/'data_lake/research/liquidation_forward_measurement_v2/readiness_20261016_v1'
    for name,source in files.items():copy_new(source,pack/name)
    body=json.dumps(dict(files={n:sha(p) for n,p in files.items()},tests_each_host=20,
      source_metadata_rechecked=True,global_oi_record_chain_audited=False,
      economic_or_execution_proof=False,financial_writes=0,runtime_changes=0),sort_keys=True,indent=2)+'\n'
    manifest=pack/'manifest.json'
    if manifest.exists():
        if manifest.read_text()!=body:raise ValueError('manifest_collision')
    else:
        with manifest.open('x') as stream:stream.write(body)
    copy_new(STAGE/report,ROOT/'research_lab/reports'/report)
    copy_new(STAGE/'LiquidationStabilizationMeasurementOwnershipV2.md',ROOT/'docs/arch/alpha_program_v1/LiquidationStabilizationMeasurementOwnershipV2.md')
    text=(STAGE/report).read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if text.count(begin)!=1 or text.count(end)!=1:raise ValueError('single_ops_section')
        (Path('/tmp/successor_full_docs')/dest).write_text('# Research update\n\n'+text.split(begin)[1].split(end)[0].strip()+'\n')
    sys.path.insert(0,str(ROOT));from tools.publish_successor_full_docs import main as publish
    sys.argv=['publish','--ops-only'];publish();print('sealed='+str(pack))


if __name__=='__main__':main()
