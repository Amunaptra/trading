"""Isolated candidate tests inside actual manager image; no exchange access.

Only /tmp receives output. Candidate is loaded in this subprocess, never into
the running consumer. Installed gateway/dispatcher remain the regression base.
"""
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path('/srv/ai-server/trading')
STAGE = Path('/tmp/tp_price_control_v1_20261019')
sys.path.insert(0, str(ROOT))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def deny(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo'):
        raise RuntimeError('candidate_test_network_denied')
    if event == 'open':
        name, mode, flags = args
        if isinstance(name, (str, bytes)):
            path = Path(name).resolve()
            if path.is_relative_to(ROOT) and ((flags or 0) & 3 or (flags or 0) & 512):
                raise RuntimeError('candidate_test_production_write_denied')


def main():
    sys.dont_write_bytecode = True
    files = [
        'execution_layer_v4/config/settings.json',
        'execution_layer_v4/config/successor_demo_activation_v2.json',
        'execution_layer_v4/config/successor_evaluation_v2.json',
        'execution_layer_v4/successor_demo_consumer_v2.py',
        'execution_layer_v4/successor_demo_gateway_v2.py',
        'execution_layer_v4/src/successor_dispatch_v2.py',
        'execution_layer_v4/src/successor_reservations_v2.py',
        'execution_layer_v4/src/successor_exit_execution_v2.py',
        'execution_layer_v4/protect_position_once.py',
    ]
    before = {name: sha(ROOT/name) for name in files}
    status_path = ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json'
    status_before = json.loads(status_path.read_text())
    sys.addaudithook(deny)
    for name, filename in (
        ('execution_layer_v4.src.successor_tp_price_control_v1', 'successor_tp_price_control_v1.py'),
        ('execution_layer_v4.tests.test_successor_tp_price_control_v1', 'test_successor_tp_price_control_v1.py'),
    ):
        importlib.import_module(name.rsplit('.', 1)[0])
        spec = importlib.util.spec_from_file_location(name, STAGE/filename)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        parent, attribute = name.rsplit('.', 1)
        setattr(sys.modules[parent], attribute, module)
        spec.loader.exec_module(module)
    modules = [
        'execution_layer_v4.tests.test_successor_tp_price_control_v1',
        'execution_layer_v4.tests.test_successor_exit_execution_v2',
        'execution_layer_v4.tests.test_successor_partial_exit_v2',
        'execution_layer_v4.tests.test_successor_exit_race_v2',
    ]
    suite = unittest.defaultTestLoader.loadTestsFromNames(modules)
    with (STAGE/'linux-tests.txt').open('w') as stream:
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    after = {name: sha(ROOT/name) for name in files}
    status = json.loads(status_path.read_text())
    receipt = dict(tests_run=result.testsRun, errors=len(result.errors), failures=len(result.failures),
                   skipped=len(result.skipped), passed=result.wasSuccessful() and not result.skipped,
                   baseline_unchanged=before == after, baseline_hashes=before,
                   candidate_hashes={p.name: sha(p) for p in STAGE.glob('*.py')},
                   network_denied=True, production_file_writes_denied=True,
                   consumer_state=status['state'], orders_enabled=status['orders_enabled'],
                   status_age_ms=int(time.time()*1000)-status['generated_at_ms'],
                   consumer_epoch_unchanged=status_before['counters']['started_at_ms'] == status['counters']['started_at_ms'],
                   natural_activation_changed=False, actual_exchange_acceptance=False,
                   overall_goal_complete=False)
    (STAGE/'tests.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt))
    if not receipt['passed'] or not receipt['baseline_unchanged'] or not receipt['consumer_epoch_unchanged']:
        raise SystemExit(1)


if __name__ == '__main__': main()
