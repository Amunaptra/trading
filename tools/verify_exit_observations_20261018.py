"""Network-denied Linux tests against staging or installed modules."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import socket
import sys
import unittest

ROOT = Path('/mnt/SlotEng/Project/trading')
if not ROOT.is_dir(): ROOT = Path('/srv/ai-server/trading')
STAGE = Path('/tmp/successor_exit_observations_20261018')


def main():
    global STAGE
    parser = argparse.ArgumentParser(); parser.add_argument('--installed', action='store_true')
    parser.add_argument('--stage', type=Path)
    args = parser.parse_args()
    if args.stage:
        if args.stage != Path('/tmp/successor_exit_observations_20261018_full_response'): raise ValueError('known_stage_required')
        STAGE = args.stage
    os.chdir(ROOT)
    def deny(*a, **k): raise AssertionError('network_forbidden')
    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = deny
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))
    import execution_layer_v4
    import execution_layer_v4.src
    import execution_layer_v4.tests
    if not args.installed:
        execution_layer_v4.__path__ = [str(STAGE), *execution_layer_v4.__path__]
        execution_layer_v4.src.__path__ = [str(STAGE/'src'), *execution_layer_v4.src.__path__]
    execution_layer_v4.tests.__path__ = [str(STAGE/'tests'), *execution_layer_v4.tests.__path__]
    suite = unittest.TestSuite()
    for name in ('test_successor_exit_observations_v1', 'test_successor_partial_exit_v2',
                 'test_successor_reservations_v2', 'test_successor_exit_execution_v2',
                 'test_successor_exit_race_v2', 'test_successor_dispatch_v2'):
        module = importlib.import_module('execution_layer_v4.tests.'+name)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful() or result.skipped or result.testsRun < 84:
        raise ValueError('complete_linux_suite_required')
    paths = {}
    for name in ('execution_layer_v4.successor_demo_gateway_v2',
                 'execution_layer_v4.src.successor_reservations_v2',
                 'execution_layer_v4.src.successor_exit_observations_v1'):
        module = importlib.import_module(name); path = Path(module.__file__)
        expected_root = ROOT if args.installed else STAGE
        if not path.resolve().is_relative_to(expected_root): raise ValueError('wrong_test_module:'+str(path))
        paths[name] = dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    proof = dict(tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                 skipped=len(result.skipped), installed=args.installed, modules=paths,
                 network_connections_allowed=False, economic_cure_established=False)
    output = STAGE/('installed_tests_v1.json' if args.installed else 'staged_tests_v1.json')
    with output.open('x') as stream: json.dump(proof, stream, sort_keys=True, indent=2)
    print(json.dumps(proof))


if __name__ == '__main__': main()
