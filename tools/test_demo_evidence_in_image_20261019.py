"""Run staged exact evidence bytes and existing unit regressions, network denied."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

stage=Path('/tmp/demo_price_evidence_20261019')
root=Path('/srv/ai-server/trading')
sys.path.insert(0,str(root))
def deny(event,args):
    if event=='socket.connect':raise RuntimeError('test_network_denied')
sys.addaudithook(deny)
modules={}
for relative in ['execution_layer_v4/src/demo_price_evidence_v1.py',
                 'execution_layer_v4/src/successor_demo_quotes_v2.py',
                 'execution_layer_v4/successor_demo_gateway_v2.py']:
    path=stage/relative
    name=relative[:-3].replace('/','.')
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    modules[relative]=hashlib.sha256(path.read_bytes()).hexdigest()
suite=unittest.TestSuite()
for filename in ['test_demo_price_evidence_v1.py','test_successor_demo_quotes_v2.py',
                 'test_successor_protection_v2.py','test_successor_protection_lot_v2.py',
                 'test_successor_full_consumer_v2.py','test_successor_consumer_batch_v2.py',
                 'test_successor_management_steps_v2.py']:
    path=(stage/'execution_layer_v4/tests'/filename if filename=='test_demo_price_evidence_v1.py'
          else root/'execution_layer_v4/tests'/filename)
    spec=importlib.util.spec_from_file_location('evidence_test_'+path.stem,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
result=unittest.TextTestRunner(verbosity=1).run(suite)
receipt=dict(tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),
             skipped=len(result.skipped),network_connect_denied=True,modules=modules)
(stage/'tests.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
if not result.wasSuccessful() or result.skipped:raise SystemExit(1)
