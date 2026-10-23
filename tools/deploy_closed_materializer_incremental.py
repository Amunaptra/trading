"""Scoped DB read-model deployment; no exchange, policy or audit-ledger writes."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest

ROOT = Path('/srv/ai-server/trading')
NAME = 'execution_layer_v4.materialize_closed_trades_duckdb'
REL = 'execution_layer_v4/materialize_closed_trades_duckdb.py'
TEST_REL = 'execution_layer_v4/tests/test_materialize_closed_trades_duckdb.py'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def save(path, value):
    path.write_text(json.dumps(value, indent=2, default=str))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('install', 'rollback'))
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    target = ROOT / REL
    if args.mode == 'rollback':
        backup = args.backup
        if backup is None or backup.resolve().parent != ROOT/'backups':
            raise ValueError('exact_backup_required')
        proof = json.loads((backup/'proof.json').read_text())
        if sha(target) != proof['installed_sha'] or sha(backup/target.name) != proof['baseline_sha']:
            raise ValueError('rollback_code_drift')
        pending = target.with_suffix('.rollback')
        shutil.copy2(backup/target.name, pending); pending.replace(target)
        print(json.dumps({'rolled_back': True, 'database_restored': False}))
        return
    baseline = sha(target)
    if baseline != '81daabaf82a6775cefa8ca27212bfb70b382c95ae63609c487e3c1dda3d62da9':
        raise ValueError('unexpected_live_preimage')
    staged = Path('/tmp/materialize_closed_trades_duckdb.py')
    staged_test = Path('/tmp/test_materialize_closed_trades_duckdb.py')
    backup = ROOT/'backups'/('closed_materializer_incremental_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir()
    shutil.copy2(target, backup/target.name)
    shutil.copy2(ROOT/TEST_REL, backup/staged_test.name)
    old = load('baseline_materializer', target)
    new = load(NAME, staged)
    tests = load('materializer_staged_tests', staged_test)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(tests))
    if not result.wasSuccessful() or result.skipped:
        raise ValueError('six_real_image_tests_required')
    ledger = ROOT/'execution_layer_v4/runtime/closed_trades.jsonl'
    source = ledger.read_bytes()
    timings = {}
    for label, module in [('baseline', old), ('incremental', new)]:
        with tempfile.TemporaryDirectory() as directory:
            isolated = Path(directory)
            path = isolated/'execution_layer_v4/runtime/closed_trades.jsonl'
            path.parent.mkdir(parents=True); path.write_bytes(source)
            first = module.materialize(isolated)
            start = time.monotonic(); second = module.materialize(isolated)
            timings[label] = dict(seconds=time.monotonic()-start, rows=second['rows'],
                                  parity=second['parity'], changed_rows=second.get('changed_rows'))
            if first['rows'] != second['rows'] or not all(second['parity'].values()):
                raise ValueError('isolated_real_ledger_parity_failed')
    if timings['incremental']['changed_rows'] != 0:
        raise ValueError('unchanged_ledger_must_not_rewrite_rows')
    if sha(target) != baseline:
        raise ValueError('concurrent_live_code_edit')
    for source_path, dest in [(staged, target), (staged_test, ROOT/TEST_REL)]:
        compile(source_path.read_bytes(), str(dest), 'exec')
        pending = dest.with_suffix('.incremental-pending')
        shutil.copy2(source_path, pending); pending.replace(dest)
    proof = dict(passed=True, tests=result.testsRun, skips=0, baseline_sha=baseline,
                 installed_sha=sha(target), timings=timings, source_rows=timings['baseline']['rows'],
                 exchange_writes=0, ledger_changed=False, policy_changed=False, restart=False)
    save(backup/'proof.json', proof)
    print(json.dumps(dict(backup=str(backup), **proof)))


if __name__ == '__main__':
    main()
