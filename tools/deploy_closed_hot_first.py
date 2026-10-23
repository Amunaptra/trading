"""Stage/install closed-sync hot path under existing sync lock, code-only rollback."""
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone
import fcntl
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import types
import unittest

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/closed_hot_first_stage')
LABEL='closed_hot_first'
EXPECTED_TESTS=29
LAST_TEST_COUNT=0
EXTRA_EVIDENCE={}
BEFORE_ROLLBACK=None
FILES=['execution_layer_v4/sync_closed_trades_once.py','execution_layer_v4/run_sync_once.sh',
       'execution_layer_v4/tests/test_successor_close_publish_priority.py',
       'execution_layer_v4/tests/test_closed_hot_first.py']
MODULES=['execution_layer_v4.tests.test_closed_hot_first',
         'execution_layer_v4.tests.test_successor_close_publish_priority',
         'execution_layer_v4.tests.test_sync_closed_trades_cpc',
         'execution_layer_v4.tests.test_materialize_closed_trades_duckdb',
         'execution_layer_v4.tests.test_ui_closed_source_scope']


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


@contextmanager
def sync_lock():
    # SAME sync container UID/namespace. No exchange write-lock interference.
    with open('/tmp/execution-layer-v4-sync.lock','a') as handle:
        deadline=time.monotonic()+150
        while True:
            try:
                fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if time.monotonic()>=deadline:raise TimeoutError('sync_cycle_still_running_no_install')
                time.sleep(.2)
        try:yield
        finally:fcntl.flock(handle,fcntl.LOCK_UN)


def test(path):
    global LAST_TEST_COUNT
    with path.open('w') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromNames(MODULES))
    LAST_TEST_COUNT=result.testsRun
    return result.wasSuccessful() and result.testsRun==EXPECTED_TESTS and not result.skipped


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('stage','install','rollback'))
    parser.add_argument('--proof',type=Path);parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='stage':
        baseline={rel:sha(ROOT/rel) for rel in FILES if (ROOT/rel).exists()}
        for rel in FILES:
            if not rel.endswith('.py'):continue
            name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1);owner=importlib.import_module(parent)
            module=types.ModuleType(name);module.__package__=parent;module.__file__=str(ROOT/rel)
            sys.modules[name]=module;setattr(owner,attr,module)
            exec(compile((STAGE/Path(rel).name).read_bytes(),str(ROOT/rel),'exec'),module.__dict__)
        if 'execution_layer_v4/run_sync_once.sh' in FILES:
            os.environ['TEST_SYNC_SCRIPT']=str(STAGE/'run_sync_once.sh')
        b=ROOT/'backups'/(LABEL+'_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
        print(json.dumps(dict(status='RUNNING_READ_ONLY_STAGED_TESTS',folder=str(b))),flush=True)
        passed=test(b/'tests.txt')
        proof=dict(passed=passed,tests=LAST_TEST_COUNT,skips=0,baseline=baseline,
            hashes={rel:sha(STAGE/Path(rel).name) for rel in FILES},exchange_calls=0,exchange_writes=0)
        (b/'proof.json').write_text(json.dumps(proof,indent=2))
        print(json.dumps(dict(proof=str(b/'proof.json'),**proof)),flush=True)
        if not proof['passed']:raise SystemExit(1)
        return
    if args.mode=='rollback':
        b=args.backup
        if b is None or b.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((b/'proof.json').read_text())
        with sync_lock():
            for rel,h in proof['original_hashes'].items():
                if sha(ROOT/rel)!=proof['installed_hashes'][rel] or sha(b/rel)!=h:raise ValueError('rollback_source_drift')
            if BEFORE_ROLLBACK:BEFORE_ROLLBACK(b)
            for rel in reversed(list(proof['original_hashes'])):
                dest=ROOT/rel;pending=dest.with_suffix('.hot-rollback');shutil.copy2(b/rel,pending);pending.replace(dest)
        print('Code restored; retained inactive new test/cadence. No restart or ledger/DB restore.');return
    staged=json.loads(args.proof.read_text())
    if (staged.get('passed') is not True or staged.get('tests')!=EXPECTED_TESTS or staged.get('skips')!=0
            or set(staged.get('hashes',{}))!=set(FILES)):raise ValueError('exact_staging_tests_required')
    policies={rel:sha(ROOT/rel) for rel in ('execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json')}
    print(json.dumps(dict(status='WAITING_EXISTING_SYNC_OWNER_LOCK_NO_RESTART')),flush=True)
    with sync_lock():
        for rel in FILES:
            if sha(STAGE/Path(rel).name)!=staged['hashes'][rel]:raise ValueError('staged_source_drift')
            if rel in staged['baseline']:
                if sha(ROOT/rel)!=staged['baseline'][rel]:raise ValueError('tested_preimage_drift')
            elif (ROOT/rel).exists():raise ValueError('unexpected_new_file')
        b=ROOT/'backups'/(LABEL+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
        shutil.copy2(args.proof,b/'staging-proof.json')
        originals=staged['baseline']
        for rel in originals:
            saved=b/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
        for rel in FILES:
            dest=ROOT/rel;pending=dest.with_suffix('.hot-pending');shutil.copy2(STAGE/Path(rel).name,pending)
            if dest.exists():pending.chmod(dest.stat().st_mode&0o777)
            pending.replace(dest)
        passed=test(b/'tests.txt')
        proof=dict(passed=passed,tests=LAST_TEST_COUNT,skips=0,original_hashes=originals,
            installed_hashes={rel:sha(ROOT/rel) for rel in FILES},policies=policies,
            exchange_writes=0,restarts=0,history_rewritten=False,legacy_interval_seconds_default=900,
            **EXTRA_EVIDENCE)
        (b/'proof.json').write_text(json.dumps(proof,indent=2))
        if not passed:
            for rel in originals:shutil.copy2(b/rel,ROOT/rel)
            raise ValueError('installed_tests_failed_original_code_restored')
        if any(sha(ROOT/rel)!=h for rel,h in policies.items()):raise ValueError('policy_drift')
    print(json.dumps(dict(backup=str(b),**proof)),flush=True)


if __name__=='__main__':main()
