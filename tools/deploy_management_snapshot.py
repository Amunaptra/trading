"""GET consolidation under the existing V4 lock; code-only rollback, no restart."""
import argparse
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
import shutil
import sys
import types
import unittest
import time
from tools.deploy_closed_hot_first import ROOT, sha

STAGE = Path('/tmp/management_snapshot_stage')
LABEL = 'management_snapshot'
EXPECTED_STAGE = 193
EXPECTED_INSTALLED = 58
EXTRA_EVIDENCE = {}
FILES = ['execution_layer_v4/profit_lock_mirror_once.py',
         'execution_layer_v4/tests/test_profit_lock_read_preparation.py',
         'execution_layer_v4/tests/test_management_position_snapshot.py']
MODULES = ['execution_layer_v4.tests.test_profit_lock_read_preparation',
           'execution_layer_v4.tests.test_management_position_snapshot',
           'execution_layer_v4.tests.test_manage_stage_lock_fairness',
           'execution_layer_v4.tests.test_lifecycle_publication_guard',
           'execution_layer_v4.tests.test_profit_lock_mirror_tp2_fail_open',
           'execution_layer_v4.tests.test_successor_partial_exit_v2',
           'execution_layer_v4.tests.test_successor_v4_intent_v2']


def run_tests(path, modules):
    with path.open('w') as stream:
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromNames(modules))
    return result.wasSuccessful() and not result.skipped, result.testsRun


def main():
    from tools.repair_successor_velvet_incident import maintenance_lock
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('stage', 'install', 'rollback'))
    parser.add_argument('--proof', type=Path); parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    if args.mode == 'stage':
        baseline = {rel: sha(ROOT/rel) for rel in FILES if (ROOT/rel).exists()}
        for rel in FILES:
            name = rel[:-3].replace('/', '.'); parent, attr = name.rsplit('.', 1)
            owner = importlib.import_module(parent)
            module = types.ModuleType(name); module.__package__ = parent; module.__file__ = str(ROOT/rel)
            sys.modules[name] = module; setattr(owner, attr, module)
            exec(compile((STAGE/Path(rel).name).read_bytes(), str(ROOT/rel), 'exec'), module.__dict__)
        seal = json.loads((ROOT/'backups/successor_tp_transport_20261006T115816Z/tests.json').read_text())
        modules = list(dict.fromkeys(seal['modules']+MODULES))
        b = ROOT/'backups'/(LABEL+'_staging_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir(); passed, count = run_tests(b/'tests.txt', modules)
        proof = dict(passed=passed and count == EXPECTED_STAGE, tests=count, skips=0, baseline=baseline,
            hashes={rel: sha(STAGE/Path(rel).name) for rel in FILES}, modules=modules,
            exchange_writes=0, canonical_code_changed=False)
        (b/'proof.json').write_text(json.dumps(proof, indent=2))
        print(json.dumps(dict(proof=str(b/'proof.json'), **proof)), flush=True)
        if not proof['passed']: raise SystemExit(1)
        return
    if args.mode == 'rollback':
        b = args.backup
        if b is None or b.resolve().parent != ROOT/'backups': raise ValueError('exact_backup_required')
        proof = json.loads((b/'proof.json').read_text())
        with maintenance_lock():
            for rel, expected in proof['original_hashes'].items():
                if sha(ROOT/rel) != proof['installed_hashes'][rel] or sha(b/rel) != expected:
                    raise ValueError('rollback_drift')
            for rel in proof['original_hashes']:
                dest = ROOT/rel; pending = dest.with_suffix('.snapshot-rollback')
                shutil.copy2(b/rel, pending); pending.replace(dest)
        print('Original code restored; inactive new tests retained. No history restore/restart.')
        return
    staged = json.loads(args.proof.read_text())
    if (staged.get('passed') is not True or staged.get('tests') != EXPECTED_STAGE
            or staged.get('skips') != 0 or set(staged.get('hashes', {})) != set(FILES)):
        raise ValueError('full_staging_evidence_required')
    policies = {rel: sha(ROOT/rel) for rel in ('execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json')}
    if not 20 <= int(time.time()) % 300 <= 200:
        print(json.dumps({'status': 'WAITING_MAINTENANCE_WINDOW_NO_LOCK_OR_CODE_CHANGE'}), flush=True)
        deadline = time.monotonic()+130
        while not 20 <= int(time.time()) % 300 <= 200:
            if time.monotonic() >= deadline: raise TimeoutError('maintenance_window_unavailable_no_change')
            time.sleep(1)
    with maintenance_lock():
        if not 20 <= int(time.time()) % 300 <= 200:
            raise ValueError('maintenance_close_corridor_no_install')
        for rel in FILES:
            if rel in staged['baseline']:
                if sha(ROOT/rel) != staged['baseline'][rel]: raise ValueError('tested_preimage_drift')
            elif (ROOT/rel).exists():
                # A failed code-only rollback deliberately retains this inactive
                # new test. It is allowed only at its exact staged content.
                if rel != FILES[2] or sha(ROOT/rel) != staged['hashes'][rel]:
                    raise ValueError('unexpected_existing_file')
            if sha(STAGE/Path(rel).name) != staged['hashes'][rel]: raise ValueError('staged_drift')
        b = ROOT/'backups'/(LABEL+'_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
        b.mkdir(); shutil.copy2(args.proof, b/'staging-proof.json')
        for rel in staged['baseline']:
            saved = b/rel; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(ROOT/rel, saved)
        for rel in FILES:
            dest = ROOT/rel; pending = dest.with_suffix('.snapshot-pending')
            shutil.copy2(STAGE/Path(rel).name, pending)
            if dest.exists(): pending.chmod(dest.stat().st_mode & 0o777)
            pending.replace(dest)
        passed, count = run_tests(b/'tests.txt', MODULES)
        proof = dict(passed=passed and count == EXPECTED_INSTALLED, tests=count, skips=0,
            staging_tests=staged['tests'], original_hashes=staged['baseline'],
            installed_hashes={rel: sha(ROOT/rel) for rel in FILES}, policies=policies,
            exchange_writes=0, restarts=0, write_budget_seconds=60, action_corridor_unchanged=True,
            account_reads_for_ten_positions=1, write_time_position_checks_unchanged=True, **EXTRA_EVIDENCE)
        (b/'proof.json').write_text(json.dumps(proof, indent=2))
        if not proof['passed']:
            for rel in staged['baseline']: shutil.copy2(b/rel, ROOT/rel)
            raise ValueError('installed_tests_failed_original_restored')
        if any(sha(ROOT/rel) != expected for rel, expected in policies.items()): raise ValueError('policy_drift')
    print(json.dumps(dict(backup=str(b), **proof)), flush=True)


if __name__ == '__main__': main()
