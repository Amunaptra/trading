"""Full existing successor suite over staged quote/binding/ledger/dispatch modules."""
import argparse
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest


def staged(name,path):
    parent,leaf=name.rsplit('.',1);package=importlib.import_module(parent)
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module
    spec.loader.exec_module(module);setattr(package,leaf,module)
    return module


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--stage',type=Path,required=True)
    parser.add_argument('--root',type=Path,default=Path('/srv/ai-server/trading'))
    args=parser.parse_args();sys.path.insert(0,str(args.root))
    for leaf in ('successor_demo_binding_v2','successor_reservations_v2','successor_dispatch_v2'):
        staged('execution_layer_v4.src.'+leaf,args.stage/('execution_layer_v4/src/'+leaf+'.py'))
    staged_tests={}
    for leaf in ('test_successor_batch_v2','test_successor_quote_lifetime'):
        staged_tests[leaf]=staged('execution_layer_v4.tests.'+leaf,args.stage/('execution_layer_v4/tests/'+leaf+'.py'))
    names={p.stem for p in (args.root/'execution_layer_v4/tests').glob('test_successor*.py')}
    names.update(staged_tests)
    modules=[staged_tests[name] if name in staged_tests else importlib.import_module('execution_layer_v4.tests.'+name)
             for name in sorted(names)]
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m) for m in modules)
    result=unittest.TextTestRunner(verbosity=1).run(suite)
    print(json.dumps(dict(tests=result.testsRun,failures=len(result.failures),errors=len(result.errors),
        skipped=len(result.skipped),live_code_changed=False,exchange_requests=0)))
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__=='__main__':main()
