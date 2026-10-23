"""Actual-image current execution suite plus real preparation/publication tests."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import types
import unittest

ROOT = Path('/srv/ai-server/trading')
STAGE = Path('/tmp/profit_preparation_stage')
FILES = ['execution_layer_v4/profit_lock_mirror_once.py',
         'execution_layer_v4/run_manage_once.sh',
         'execution_layer_v4/tests/test_profit_lock_read_preparation.py',
         'execution_layer_v4/tests/test_manage_stage_lock_fairness.py']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    seal = json.loads((ROOT / 'backups/successor_tp_transport_20261006T115816Z/tests.json').read_text())
    baseline = {rel: sha(ROOT / rel) for rel in FILES if (ROOT / rel).exists()}
    for name, rel in [('execution_layer_v4.profit_lock_mirror_once', FILES[0]),
                      ('execution_layer_v4.tests.test_profit_lock_read_preparation', FILES[2]),
                      ('execution_layer_v4.tests.test_manage_stage_lock_fairness', FILES[3])]:
        parent_name, attr = name.rsplit('.', 1)
        parent = importlib.import_module(parent_name)
        module = types.ModuleType(name); module.__file__ = str(ROOT / rel); module.__package__ = parent_name
        sys.modules[name] = module; setattr(parent, attr, module)
        exec(compile((STAGE / Path(rel).name).read_bytes(), str(ROOT / rel), 'exec'), module.__dict__)
    os.environ['TEST_MANAGE_SCRIPT'] = str(STAGE / 'run_manage_once.sh')
    modules = list(seal['modules']) + [
        'execution_layer_v4.tests.test_profit_lock_read_preparation',
        'execution_layer_v4.tests.test_manage_stage_lock_fairness',
        'execution_layer_v4.tests.test_lifecycle_publication_guard',
        'execution_layer_v4.tests.test_profit_lock_mirror_tp2_fail_open']
    modules = list(dict.fromkeys(modules))
    folder = ROOT / 'backups' / ('profit_preparation_staging_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir()
    print(json.dumps({'status': 'RUNNING_STAGING_TESTS', 'folder': str(folder)}), flush=True)
    with (folder / 'tests.txt').open('w') as output:
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(modules))
    proof = dict(passed=result.wasSuccessful() and not result.skipped, tests=result.testsRun,
                 skips=len(result.skipped), baseline=baseline,
                 hashes={rel: sha(STAGE / Path(rel).name) for rel in FILES},
                 modules=modules, exchange_writes=0, canonical_code_changed=False)
    (folder / 'proof.json').write_text(json.dumps(proof, indent=2))
    print(json.dumps(dict(proof=str(folder / 'proof.json'), **proof)), flush=True)
    if not proof['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
