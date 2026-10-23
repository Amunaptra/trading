"""Cold UI-only regression in the actual image, with network forbidden."""
import argparse
import importlib.util
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
    suite=unittest.TestSuite();functions=0
    names=['test_ui_bounded_transport','test_ui_closed_source_scope','test_ui_funding_basis','test_ui_stale_closed_overlap']
    if (a.root/'execution_layer_v4/tests/test_ui_evaluation_epoch.py').exists():
        names.append('test_ui_evaluation_epoch')
    with patch.object(socket.socket,'connect',side_effect=AssertionError('network_forbidden')):
        for name in names:
            spec=importlib.util.spec_from_file_location(name,a.root/'execution_layer_v4/tests'/f'{name}.py')
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
            for key,value in vars(module).items():
                if key.startswith('test_') and callable(value):
                    suite.addTest(unittest.FunctionTestCase(value));functions+=1
        result=unittest.TextTestRunner(verbosity=1).run(suite)
    print(json.dumps({'tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),
                      'skipped':len(result.skipped),'network_forbidden':True,'function_tests':functions}))
    if not result.wasSuccessful():raise SystemExit(1)

if __name__=='__main__':main()
