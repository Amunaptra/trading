"""Exact staged-proof cold funding install. Never restores a trading ledger."""
import argparse
from datetime import datetime,timezone
import fcntl
import json
from pathlib import Path
import shutil
import subprocess
from stage_successor_income_pages import ROOT,FILES,digest


def sha(path):return digest(path) if path.exists() else None


def restore(backup,proof):
    files=tuple(proof['original_hashes'])
    if not set(files)<=set(FILES) or set(files)!=set(proof['installed_hashes']):
        raise ValueError('exact_whitelisted_backup_files_required')
    for rel in files:
        current=sha(ROOT/rel)
        if current not in (proof['original_hashes'][rel],proof['installed_hashes'][rel]):
            raise ValueError('postinstall_drift:'+rel)
    # Collector first, helpers last; journal/cache evidence is never deleted.
    order=['tools/reconcile_successor_funding.py']+[n for n in reversed(files) if n!='tools/reconcile_successor_funding.py']
    for rel in order:
        if proof['original_hashes'][rel] is None:
            if (ROOT/rel).exists():(ROOT/rel).unlink()
        else:shutil.copy2(backup/'preimage'/rel,ROOT/rel)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--stage-proof',type=Path)
    parser.add_argument('--rollback',type=Path);args=parser.parse_args()
    runtime=ROOT/'research_lab/runtime/successor_funding'
    with (runtime/'refresh.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.rollback:
            backup=args.rollback.resolve()
            if backup.parent!=ROOT/'backups' or not backup.name.startswith('successor_funding_rollover_install_'):
                raise ValueError('exact_rollover_backup_required')
            proof=json.loads((backup/'proof.json').read_text())
            restore(backup,proof)
            subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True,capture_output=True)
            print('cold_code_restored_history_journal_retained');return
        stage=args.stage_proof.resolve()
        if stage.parent!=ROOT/'backups' or not stage.name.startswith('successor_funding_history_stage_'):
            raise ValueError('exact_stage_proof_required')
        evidence=json.loads((stage/'proof.json').read_text())
        tests=json.loads((stage/'tests.log').read_text().splitlines()[0])
        if (evidence['status']!='STAGED_TESTS_PASS' or evidence['test_exit_code']!=0
                or tests!=dict(tests=102,skipped=0,passed=True)):
            raise ValueError('exact_102_linux_stage_required')
        for rel in FILES:
            if sha(ROOT/rel)!=evidence['original_hashes'][rel]:raise ValueError('canonical_preimage_drift:'+rel)
            if sha(stage/rel)!=evidence['staged_sources'][rel]:raise ValueError('staged_source_drift:'+rel)
        for rel,h in evidence['boundary_before'].items():
            if sha(ROOT/rel)!=h:raise ValueError('boundary_drift:'+rel)
        backup=ROOT/'backups'/('successor_funding_rollover_install_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir(exist_ok=False)
        for rel in FILES:
            dest=backup/'staged'/rel;dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(stage/rel,dest)
            if rel.endswith('.py'):compile(dest.read_text(),rel,'exec')
            if (ROOT/rel).exists():
                old=backup/'preimage'/rel;old.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(ROOT/rel,old)
        proof=dict(status='PREPARED',original_hashes=evidence['original_hashes'],
            installed_hashes=evidence['staged_sources'],stage_proof=str(stage),tests=102,skipped=0,
            exchange_writes=0,ownership_ledger_writes=0,journal_data_restore=False,
            boundary_hashes={n:h for n,h in evidence['boundary_before'].items() if n not in FILES})
        (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
        order=[n for n in FILES if n!='tools/reconcile_successor_funding.py']+['tools/reconcile_successor_funding.py']
        try:
            for rel in order:
                dest=ROOT/rel;dest.parent.mkdir(parents=True,exist_ok=True)
                pending=dest.with_name(dest.name+'.rollover-pending')
                shutil.copy2(backup/'staged'/rel,pending);pending.replace(dest)
            if any(sha(ROOT/n)!=h for n,h in proof['boundary_hashes'].items()):
                raise ValueError('postinstall_financial_boundary_drift')
            subprocess.run(['docker','kill','--signal=HUP','ix-trading-v4-ui-1'],check=True,capture_output=True)
            proof['status']='INSTALLED'
        except Exception:
            restore(backup,proof);proof['status']='FAILED_COLD_CODE_RESTORED'
            (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
            raise
        (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
        print(json.dumps(dict(backup=str(backup),status=proof['status'],tests=102,
                             financial_boundary_unchanged=True)))


if __name__=='__main__':main()
