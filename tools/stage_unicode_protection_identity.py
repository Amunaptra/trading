"""Actual-image isolated protection/closure regressions. Stage only."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/unicode_protection_identity')
BASELINE={
 'execution_layer_v4/protect_position_once.py':'a86e21c85c0ac72d42fc4b71447976c155eb6d6c67f950a8be61a4c55ccd1529',
 'execution_layer_v4/profit_lock_mirror_once.py':'8f0f2ffc639be9b80211270697101e02a8779ffd603bfff17504d5a8310ee30b',
 'execution_layer_v4/sync_closed_trades_once.py':'6cee7ecfc172268ee87c6e99d04cc7cb60062592030ab4a07843dbb53a088ff8'}
FILES=[*BASELINE,'execution_layer_v4/src/protection_client_ids.py',
       'execution_layer_v4/tests/test_unicode_protection_client_ids.py']
TEST_SUPPORT=['execution_layer_v4/tests/test_protection_duplicate_ack.py',
              'execution_layer_v4/tests/test_cpc_single_target_protection.py',
              'research_lab/alpha_program_v1/tests/test_cpc_v4_adapter.py']
MODULES=['execution_layer_v4.tests.test_'+n for n in (
 'unicode_protection_client_ids','successor_dispatch_v2','successor_reservations_v2',
 'successor_protection_v2','successor_protection_lot_v2','successor_partial_exit_v2',
 'successor_exit_execution_v2','successor_exit_race_v2','successor_external_close_v2',
 'successor_external_reader_v2','successor_external_recovery_v2','successor_read_recovery_v2',
 'successor_batch_v2','successor_consumer_batch_v2','successor_consumer_parallel_v2',
 'ui_funding_basis','sync_closed_trades_cpc',
 'profit_lock_read_preparation','profit_lock_mirror_tp2_fail_open',
 'materialize_closed_trades_duckdb')]
LEGACY_INCOMPATIBLE=['test_protection_duplicate_ack','test_cpc_single_target_protection',
                     'test_cpc_protection_plan']


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None


def main():
    if any(sha(ROOT/n)!=h for n,h in BASELINE.items()):
        raise ValueError('exact_unicode_protection_preimage_required')
    backup=ROOT/'backups'/('unicode_protection_identity_stage_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    for folder in ('src','tests'):
        shutil.copytree(ROOT/'execution_layer_v4'/folder,backup/folder,
                        ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    shutil.copytree(ROOT/'research_lab/alpha_program_v1/tests',backup/'research_tests',
                    ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    for name in FILES:
        target=(backup/Path(name).parts[-2]/Path(name).name if '/src/' in name or '/tests/' in name
                else backup/Path(name).name)
        shutil.copy2(STAGE/Path(name).name,target)
    for name in TEST_SUPPORT:
        target=(backup/'tests'/Path(name).name if name.startswith('execution_layer_v4/')
                else backup/'research_tests'/Path(name).name)
        target.parent.mkdir(exist_ok=True)
        shutil.copy2(STAGE/Path(name).name,target)
    shutil.copy2(__file__,backup/'runner.py')
    image=subprocess.check_output(['docker','inspect','--format','{{.Image}}','ix-trading-v4-manager-1'],text=True).strip()
    cmd=['docker','run','--rm','--network','none','--read-only','--memory','512m','--cpus','.5',
        '--user','1000:1000','--tmpfs','/tmp:rw,nosuid,size=64m,mode=1777',
        '-e','PYTHONDONTWRITEBYTECODE=1','-v',str(ROOT)+':/srv/ai-server/trading:ro']
    for folder in ('src','tests'):
        cmd+=['-v',str(backup/folder)+':/srv/ai-server/trading/execution_layer_v4/'+folder+':ro']
    for name in BASELINE:
        cmd+=['-v',str(backup/Path(name).name)+':/srv/ai-server/trading/'+name+':ro']
    cmd+=['-v',str(backup/'research_tests')+
          ':/srv/ai-server/trading/research_lab/alpha_program_v1/tests:ro']
    code=("import unittest,json;names="+repr(MODULES)+
        ";r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names));"
        "print('EXACT_RESULT '+json.dumps(dict(tests=r.testsRun,skips=len(r.skipped),passed=r.wasSuccessful())));"
        "raise SystemExit(not(r.wasSuccessful() and r.testsRun>=131 and not r.skipped))")
    run=subprocess.run(cmd+['-w','/srv/ai-server/trading',image,'python','-c',code],
                       text=True,capture_output=True,timeout=60)
    (backup/'tests.txt').write_text(run.stdout+run.stderr)
    lines=[s[13:] for s in run.stdout.splitlines() if s.startswith('EXACT_RESULT ')]
    result=json.loads(lines[-1]) if lines else {}
    proof=dict(passed=run.returncode==0 and all(sha(ROOT/n)==h for n,h in BASELINE.items()),
        result=result,modules=MODULES,image=image,network='none',
        baseline=BASELINE,hashes={n:sha(STAGE/Path(n).name) for n in FILES},
        canonical_code_changed=False,exchange_calls=0,ledger_writes=0,service_restarts=0,
        actual_unicode_protected_fill_proven=False)
    proof['legacy_cpc_acceptance_proven']=False
    proof['legacy_incompatible_modules']=LEGACY_INCOMPATIBLE
    proof['legacy_failure_evidence']='unicode_protection_identity_stage_20261009T081927Z'
    (backup/'proof.json').write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(backup=str(backup),**proof)),flush=True)
    if not proof['passed']:
        print(run.stderr[-6000:]);raise SystemExit(1)


if __name__=='__main__':
    main()
