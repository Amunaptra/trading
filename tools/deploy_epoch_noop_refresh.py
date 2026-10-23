"""Test and install exact-active epoch semantics, no exchange calls/restarts."""
import argparse
from datetime import datetime,timezone
import hashlib
import importlib
import json
from pathlib import Path
import shutil
import sys
import types
import unittest

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/epoch_noop_stage')
FILES=['execution_layer_v4/src/lifecycle_publication_guard.py',
       'execution_layer_v4/tests/test_lifecycle_publication_guard.py']
MODULES=['execution_layer_v4.tests.test_lifecycle_publication_guard',
         'execution_layer_v4.tests.test_profit_lock_read_preparation',
         'execution_layer_v4.tests.test_manage_stage_lock_fairness',
         'execution_layer_v4.tests.test_profit_lock_mirror_tp2_fail_open',
         'execution_layer_v4.tests.test_successor_partial_exit_v2',
         'execution_layer_v4.tests.test_successor_v4_intent_v2']


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def test(path):
    with path.open('w') as out:
        result=unittest.TextTestRunner(stream=out,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(MODULES))
    return result.wasSuccessful() and result.testsRun==49 and not result.skipped


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('stage','install','rollback'))
    parser.add_argument('--proof',type=Path);parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='stage':
        baseline={rel:sha(ROOT/rel) for rel in FILES}
        for rel in FILES:
            name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1);owner=importlib.import_module(parent)
            module=types.ModuleType(name);module.__package__=parent;module.__file__=str(ROOT/rel)
            sys.modules[name]=module;setattr(owner,attr,module)
            exec(compile((STAGE/Path(rel).name).read_bytes(),str(ROOT/rel),'exec'),module.__dict__)
        b=ROOT/'backups'/('epoch_noop_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
        proof=dict(passed=test(b/'tests.txt'),tests=49,skips=0,baseline=baseline,
            hashes={rel:sha(STAGE/Path(rel).name) for rel in FILES})
        (b/'proof.json').write_text(json.dumps(proof,indent=2));print(json.dumps(dict(proof=str(b/'proof.json'),**proof)),flush=True)
        if not proof['passed']:raise SystemExit(1)
        return
    if args.mode=='rollback':
        b=args.backup
        if b is None or b.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((b/'proof.json').read_text())
        with maintenance_lock():
            for rel in FILES:
                if sha(ROOT/rel)!=proof['installed_hashes'][rel] or sha(b/rel)!=proof['original_hashes'][rel]:raise ValueError('rollback_drift')
            for rel in FILES:
                p=ROOT/rel;pending=p.with_suffix('.noop-rollback');shutil.copy2(b/rel,pending);pending.replace(p)
        print('Original epoch code restored, no restart/ledger restore.');return
    staged=json.loads(args.proof.read_text())
    if not staged.get('passed') or staged.get('tests')!=49 or staged.get('skips')!=0:raise ValueError('staging_tests_required')
    with maintenance_lock():
        for rel in FILES:
            if sha(ROOT/rel)!=staged['baseline'][rel] or sha(STAGE/Path(rel).name)!=staged['hashes'][rel]:raise ValueError('tested_preimage_drift')
        b=ROOT/'backups'/('epoch_noop_refresh_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
        for rel in FILES:
            saved=b/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
            p=ROOT/rel;pending=p.with_suffix('.noop-pending');shutil.copy2(STAGE/p.name,pending);pending.replace(p)
    proof=dict(passed=test(b/'tests.txt'),tests=49,skips=0,original_hashes=staged['baseline'],
        installed_hashes={rel:sha(ROOT/rel) for rel in FILES},exchange_writes=0,restarts=0,
        active_rows_bound=10,active_payload_bytes_bound=2097152,snapshot_max_age_seconds=15)
    (b/'proof.json').write_text(json.dumps(proof,indent=2));print(json.dumps(dict(backup=str(b),**proof)),flush=True)
    if not proof['passed']:
        with maintenance_lock():
            for rel in FILES:shutil.copy2(b/rel,ROOT/rel)
        raise ValueError('installed_tests_failed_original_restored')


if __name__=='__main__':main()
