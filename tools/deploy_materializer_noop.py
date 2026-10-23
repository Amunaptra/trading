"""No-op DB publication tests/deploy using the established sync lock only."""
import argparse
from datetime import datetime,timezone
import hashlib
import importlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from tools.deploy_closed_hot_first import ROOT,sha,sync_lock

STAGE=Path('/tmp/materializer_noop_stage')
FILES=['execution_layer_v4/materialize_closed_trades_duckdb.py',
       'execution_layer_v4/tests/test_materialize_closed_trades_duckdb.py']
MODULES=['execution_layer_v4.tests.test_materialize_closed_trades_duckdb',
         'execution_layer_v4.tests.test_closed_hot_first',
         'execution_layer_v4.tests.test_successor_close_publish_priority',
         'execution_layer_v4.tests.test_sync_closed_trades_cpc',
         'execution_layer_v4.tests.test_ui_closed_source_scope']


def test(path):
    with path.open('w') as stream:
        result=unittest.TextTestRunner(stream=stream,verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromNames(MODULES))
    return result.wasSuccessful() and result.testsRun==32 and not result.skipped


def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('stage','install','rollback'))
    parser.add_argument('--proof',type=Path);parser.add_argument('--backup',type=Path);args=parser.parse_args()
    if args.mode=='stage':
        baseline={rel:sha(ROOT/rel) for rel in FILES}
        for rel in FILES:
            name=rel[:-3].replace('/','.');parent,attr=name.rsplit('.',1);owner=importlib.import_module(parent)
            module=types.ModuleType(name);module.__package__=parent;module.__file__=str(ROOT/rel)
            sys.modules[name]=module;setattr(owner,attr,module)
            exec(compile((STAGE/Path(rel).name).read_bytes(),str(ROOT/rel),'exec'),module.__dict__)
        b=ROOT/'backups'/('materializer_noop_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
        passed=test(b/'tests.txt')
        if not passed:raise ValueError('actual_32_staging_tests_required')
        from execution_layer_v4.materialize_closed_trades_duckdb import materialize
        source=ROOT/'execution_layer_v4/runtime/closed_trades.jsonl'
        with sync_lock():
            if source.stat().st_size>16777216:raise ValueError('isolated_ledger_copy_bound')
            snapshot=source.read_bytes()
        with tempfile.TemporaryDirectory(prefix='materializer_noop_test_') as folder:
            isolated=Path(folder);ledger=isolated/'execution_layer_v4/runtime/closed_trades.jsonl'
            ledger.parent.mkdir(parents=True);ledger.write_bytes(snapshot)
            first=materialize(isolated)
            database=isolated/'data_lake/duckdb/trading_research.duckdb'
            original=(sha(database),database.stat().st_mtime_ns)
            second=materialize(isolated)
            unchanged=original==(sha(database),database.stat().st_mtime_ns)
            parity=all(second['parity'].values())
            passed=bool(unchanged and parity and not second['database_write_performed']
                and second['changed_rows']==0 and first['rows']==second['rows'])
        proof=dict(passed=passed,tests=32,skips=0,baseline=baseline,
            hashes={rel:sha(STAGE/Path(rel).name) for rel in FILES},exchange_calls=0,exchange_writes=0,
            isolated_actual_ledger_rows=second['rows'],isolated_database_bytes_and_mtime_unchanged=unchanged,
            isolated_full_parity=parity,source_sha256=hashlib.sha256(snapshot).hexdigest())
        (b/'proof.json').write_text(json.dumps(proof,indent=2))
        print(json.dumps(dict(proof=str(b/'proof.json'),**proof)),flush=True)
        if not passed:raise SystemExit(1)
        return
    if args.mode=='rollback':
        b=args.backup
        if b is None or b.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((b/'proof.json').read_text())
        with sync_lock():
            for rel,h in proof['original_hashes'].items():
                if sha(ROOT/rel)!=proof['installed_hashes'][rel] or sha(b/rel)!=h:raise ValueError('rollback_drift')
            for rel in FILES:
                dest=ROOT/rel;pending=dest.with_suffix('.noop-rollback');shutil.copy2(b/rel,pending);pending.replace(dest)
        print('Code restored. No ledger or DB restore, no restart.');return
    staged=json.loads(args.proof.read_text())
    if (staged.get('passed') is not True or staged.get('tests')!=32 or staged.get('skips')!=0
            or set(staged.get('hashes',{}))!=set(FILES)
            or staged.get('isolated_database_bytes_and_mtime_unchanged') is not True
            or staged.get('isolated_full_parity') is not True):raise ValueError('exact_staging_evidence_required')
    policies={rel:sha(ROOT/rel) for rel in ('execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json')}
    print(json.dumps(dict(status='WAITING_EXISTING_SYNC_LOCK_NO_RESTART')),flush=True)
    with sync_lock():
        for rel in FILES:
            if sha(ROOT/rel)!=staged['baseline'][rel] or sha(STAGE/Path(rel).name)!=staged['hashes'][rel]:
                raise ValueError('tested_preimage_or_stage_drift')
        b=ROOT/'backups'/('materializer_noop_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'));b.mkdir()
        shutil.copy2(args.proof,b/'staging-proof.json')
        for rel in FILES:
            saved=b/rel;saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/rel,saved)
            dest=ROOT/rel;pending=dest.with_suffix('.noop-pending');shutil.copy2(STAGE/Path(rel).name,pending)
            pending.chmod(dest.stat().st_mode&0o777);pending.replace(dest)
        proof=dict(passed=test(b/'tests.txt'),tests=32,skips=0,original_hashes=staged['baseline'],
            installed_hashes={rel:sha(ROOT/rel) for rel in FILES},policies=policies,
            exchange_writes=0,restarts=0,history_rewritten=False)
        (b/'proof.json').write_text(json.dumps(proof,indent=2))
        if not proof['passed']:
            for rel in FILES:shutil.copy2(b/rel,ROOT/rel)
            raise ValueError('installed_tests_failed_original_restored')
        if any(sha(ROOT/rel)!=h for rel,h in policies.items()):raise ValueError('policy_drift')
    print(json.dumps(dict(backup=str(b),**proof)),flush=True)


if __name__=='__main__':main()
