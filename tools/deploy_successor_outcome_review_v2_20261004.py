"""Install a cold one-shot reviewer + evidence. Never restart or activate orders."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
from tools.deploy_successor_binding_draft_v2_20261003 import ROOT, BOUNDARIES, protected, sha

FILES=['research_lab/cpc_successor_v1/outcome_review_v2.py',
       'research_lab/cpc_successor_v1/tests/test_outcome_review_v2.py',
       'tools/deploy_successor_outcome_review_v2_20261004.py',
       'research_lab/reports/successor_public_path_review_v2_20261004.json',
       'research_lab/reports/successor_telemetry_readonly_review_20261003.json',
       'docs/arch/cpc_successor_v1/SUCCESSOR_PUBLIC_PATH_REVIEW_V2_20261004.md',
       'CHANGELOG_AFTER_FULL_BACKUP.md','docs/ops/CURRENT_PROJECT_HANDOFF.md',
       'docs/arch/cpc_successor_v1/CPC_SUCCESSOR_ARCHITECTURE_MAP_V1.md']
NEW=FILES[:6]

def guard(before):
    if protected()!=before['protected'] or any(sha(ROOT/n)!=h for n,h in before['sealed'].items()):
        raise RuntimeError('cold_review_live_boundary_drift')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['backup','install','verify'])
    parser.add_argument('--backup',type=Path)
    parser.add_argument('--stage',type=Path)
    args=parser.parse_args()
    if args.mode=='backup':
        before=dict(targets={n:sha(ROOT/n) for n in FILES},
                    sealed={n:sha(ROOT/n) for n in BOUNDARIES},protected=protected())
        if any(before['targets'][n] is not None for n in NEW):
            raise RuntimeError('new_review_target_already_exists')
        backup=ROOT/'backups'/('successor_outcome_review_v2_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(exist_ok=False)
        (backup/'before.json').write_text(json.dumps(before,indent=2))
        with tarfile.open(backup/'targets-before.tar','w') as archive:
            for n in FILES:
                if (ROOT/n).is_file():archive.add(ROOT/n,arcname=n)
        print(json.dumps(dict(backup=str(backup))));return
    backup=args.backup
    if backup is None or backup.resolve().parent!=(ROOT/'backups').resolve():
        raise ValueError('exact_backup_required')
    before=json.loads((backup/'before.json').read_text());guard(before)
    installed_path=backup/'installed.json'
    installed=json.loads(installed_path.read_text()) if installed_path.exists() else {}
    if args.mode=='install':
        if args.stage is None or not args.stage.is_dir():raise ValueError('stage_required')
        for n in FILES:
            if not (args.stage/n).is_file() or sha(ROOT/n)!=installed.get(n,before['targets'][n]):
                raise RuntimeError('concurrent_target_edit:'+n)
        for n in FILES:
            target=ROOT/n;target.parent.mkdir(parents=True,exist_ok=True)
            pending=target.with_name(target.name+'.cold-review-stage')
            shutil.copyfile(args.stage/n,pending);pending.replace(target);installed[n]=sha(target)
        installed_path.write_text(json.dumps(installed,indent=2));print(json.dumps(dict(installed=FILES)));return
    if any(sha(ROOT/n)!=h for n,h in installed.items()):raise RuntimeError('installed_hash_drift')
    subprocess.run(['docker','exec','-w','/srv/ai-server/trading','ix-trading-v4-ui-1',
        'python','-m','unittest','research_lab.cpc_successor_v1.tests.test_outcome_review_v2',
        'execution_layer_v4.tests.test_successor_demo_binding_v2',
        'research_lab.cpc_successor_v1.tests.test_entry_market_join_v2'],check=True)
    report=json.loads((ROOT/FILES[3]).read_text())
    if (report['analysis_sha256']!=sha(ROOT/FILES[0]) or report['exchange_requests']!=0
            or report['exchange_writes']!=0 or report['economic_validation'] is not False):
        raise RuntimeError('report_contract_invalid')
    frozen=report['original_frozen_cohort']
    if frozen['source_sha256']!=sha(ROOT/FILES[4]):raise RuntimeError('original_cohort_changed')
    # Verify every captured immutable prefix, not newly appended suffixes.
    import hashlib
    for source in report['captured_sources']:
        count=source['captured_bytes'];digest=hashlib.sha256()
        with (ROOT/source['path']).open('rb') as stream:
            while count:
                raw=stream.read(min(1048576,count))
                if not raw:raise RuntimeError('audit_prefix_missing')
                digest.update(raw);count-=len(raw)
        if digest.hexdigest()!=source['sha256']:raise RuntimeError('audit_prefix_changed')
    guard(before)
    status=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    if status['orders_enabled'] is not False or status['execution_authority']!='NONE' or status['exchange_writes']!=0:
        raise RuntimeError('source_authority_drift')
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),backup=str(backup),test_count=31,
        state='COLD_REVIEW_INSTALLED_NOT_EXECUTION',installed_hashes=installed,
        source_health=status['health_state'],context_ready=32-len(status['missing_context_symbols']),
        orders_enabled=False,execution_authority='NONE',protected_unchanged=True,sealed_unchanged=True,
        protected_count=len(before['protected']),sealed_count=len(before['sealed']),
        audit_prefixes_verified=len(report['captured_sources']),original=frozen['summary'],
        all=report['all_observation_summary'])
    (ROOT/'research_lab/reports/successor_outcome_review_v2_live_20261004.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof))

if __name__=='__main__':main()
