"""Load the two staged modules in this test process only, never a live worker."""
import argparse
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest


def staged(name, path):
    parent, leaf=name.rsplit('.',1)
    package=importlib.import_module(parent)
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    setattr(package,leaf,module)
    return module


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--stage',type=Path,required=True)
    parser.add_argument('--root',type=Path,default=Path('/srv/ai-server/trading'))
    args=parser.parse_args();sys.path.insert(0,str(args.root))
    staged('execution_layer_v4.src.successor_demo_quotes_v2',args.stage/'execution_layer_v4/src/successor_demo_quotes_v2.py')
    staged('execution_layer_v4.successor_demo_gateway_v2',args.stage/'execution_layer_v4/successor_demo_gateway_v2.py')
    modules=[]
    for leaf in ('test_successor_rest_quote_clock','test_successor_read_recovery_v2','test_successor_consumer_batch_v2'):
        modules.append(staged('execution_layer_v4.tests.'+leaf,args.stage/('execution_layer_v4/tests/'+leaf+'.py')))
    for leaf in ('test_successor_demo_quotes_v2','test_successor_dispatch_v2'):
        modules.append(importlib.import_module('execution_layer_v4.tests.'+leaf))
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m) for m in modules)
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    print(json.dumps(dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),
        skipped=len(result.skipped),live_code_changed=False,exchange_requests=0)))
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__=='__main__':main()
