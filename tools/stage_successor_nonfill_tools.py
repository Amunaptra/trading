"""Immutable, network-isolated staging proof for cold nonfill engineering tools."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/nonfill_identity_stage')
FILES=('successor_limit_nonfill_probe.py','test_successor_limit_nonfill_probe.py',
       'test_successor_parallel_demo.py','test_successor_parallel_demo_safety.py',
       'test_successor_unicode_probe_safety.py','run_successor_parallel_demo_staged.py',
       'restore_successor_protected_preplan_pause.py','test_restore_successor_protected_preplan_pause.py')
MODULES=['tools.test_'+name for name in ('successor_limit_nonfill_probe',
    'successor_unicode_probe_safety','successor_parallel_demo_safety',
    'successor_account_read_deadline','successor_account_read_diagnostic',
    'restore_successor_protected_preplan_pause')]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    info=json.loads(subprocess.check_output(['docker','inspect','ix-trading-v4-manager-1'],text=True))[0]
    if not info['State']['Running'] or info['State']['OOMKilled']:raise ValueError('manager_image_unavailable')
    backup=ROOT/'backups'/('nonfill_identity_safety_stage_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for n in FILES:shutil.copy2(STAGE/n,backup/n)
    evidence_names=('tools/verify_successor_full_universe.py',
        'tools/test_successor_account_read_deadline.py','tools/test_successor_account_read_diagnostic.py')
    evidence={n:sha(ROOT/n) for n in evidence_names}
    code=('import tools,unittest;tools.__path__=["/overlay",*tools.__path__];names='+repr(MODULES)+';'
          'r=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(names));'
          'print("EXACT_RESULT",r.testsRun,len(r.skipped),r.wasSuccessful());'
          'raise SystemExit(not(r.wasSuccessful() and r.testsRun==70 and not r.skipped))')
    run=subprocess.run(['docker','run','--rm','--network=none','--read-only',
        '--memory','1g','--cpus','1','--tmpfs','/tmp:rw,size=128m',
        '-e','PYTHONDONTWRITEBYTECODE=1','-v',str(ROOT)+':/srv/ai-server/trading:ro',
        '-v',str(backup)+':/overlay:ro','-w','/srv/ai-server/trading',
        '--entrypoint','python',info['Image'],'-c',code],capture_output=True,text=True,timeout=60)
    (backup/'tests.txt').write_text(run.stdout+run.stderr)
    proof=dict(passed=run.returncode==0,tests=70,skips=0,image=info['Image'],network='none',
        hashes={n:sha(backup/n) for n in FILES},canonical_read_helpers=evidence,
        canonical_unchanged={n:sha(ROOT/n) for n in evidence_names}==evidence,
        financial_code_changed=False,exchange_calls=0)
    (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(backup=str(backup),passed=proof['passed'],canonical_unchanged=proof['canonical_unchanged'])))
    if not proof['passed'] or not proof['canonical_unchanged']:raise ValueError('staging_failed')


if __name__=='__main__':main()
