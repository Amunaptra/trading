"""Install exact tested additive collector support before runtime deployment."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from tools.deploy_closed_hot_first import ROOT,sha,sync_lock

FILES=['tools/collect_successor_exit_integration_proof.py','tools/test_successor_integration_seal.py']
STAGE=Path('/tmp/closed_session_stage')


def replace(source,target):
    pending=target.with_suffix('.session-seal-pending')
    shutil.copy2(source,pending);pending.chmod(target.stat().st_mode&0o777);pending.replace(target)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('install','rollback'))
    parser.add_argument('--proof',type=Path);parser.add_argument('--backup',type=Path)
    args=parser.parse_args()
    if args.mode=='rollback':
        backup=args.backup
        if backup is None or backup.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((backup/'proof.json').read_text())
        with sync_lock():
            for rel in FILES:
                if sha(ROOT/rel)!=proof['installed_hashes'][rel] or sha(backup/rel)!=proof['original_hashes'][rel]:
                    raise ValueError('seal_rollback_drift')
            for rel in FILES:replace(backup/rel,ROOT/rel)
        print('Collector code restored only; no runtime/financial restore.');return
    if args.proof is None or args.proof.resolve().parent.parent!=ROOT/'backups':raise ValueError('exact_stage_proof_required')
    stage=json.loads(args.proof.read_text())
    if (stage.get('passed') is not True or stage.get('tests')!=47 or stage.get('skips')!=0
            or set(stage.get('hashes',{}))!=set(FILES) or set(stage.get('baseline',{}))!=set(FILES)):
        raise ValueError('exact_47_tests_required')
    with sync_lock():
        for rel in FILES:
            if sha(ROOT/rel)!=stage['baseline'][rel] or sha(STAGE/Path(rel).name)!=stage['hashes'][rel]:
                raise ValueError('seal_preimage_or_stage_drift')
        backup=ROOT/'backups'/('closed_session_tools_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        backup.mkdir()
        for rel in FILES:
            saved=backup/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
        try:
            for rel in FILES:replace(STAGE/Path(rel).name,ROOT/rel)
            with (backup/'tests.txt').open('w') as output:
                result=unittest.TextTestRunner(stream=output,verbosity=2).run(
                    unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_integration_seal'))
            if not result.wasSuccessful() or result.testsRun!=47 or result.skipped:
                raise ValueError('installed_47_tests_failed')
            checked=subprocess.run([sys.executable,'-m','tools.collect_successor_exit_integration_proof'],
                capture_output=True,text=True,timeout=40,check=True,cwd=ROOT)
        except BaseException:
            for rel in FILES:replace(backup/rel,ROOT/rel)
            raise
        proof=dict(passed=True,tests=47,skips=0,original_hashes=stage['baseline'],
            installed_hashes={rel:sha(ROOT/rel) for rel in FILES},pre_runtime_integration=checked.stdout.strip(),
            exchange_writes=0,restarts=0,runtime_sources_changed=False)
        (backup/'proof.json').write_text(json.dumps(proof,indent=2))
        shutil.copy2(args.proof,backup/'staging-proof.json')
    print(json.dumps(dict(backup=str(backup),**proof)),flush=True)


if __name__=='__main__':main()
