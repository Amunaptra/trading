"""Staged evidence-only repair tests in actual image, all connects forbidden."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

STAGE=Path('/tmp/demo_price_evidence_capacity_20261019')
ROOT=Path('/srv/ai-server/trading')
sys.path.insert(0,str(ROOT))
def deny(event,args):
    if event=='socket.connect':raise RuntimeError('test_network_denied')
sys.addaudithook(deny)
module_name='execution_layer_v4.src.demo_price_evidence_v1'
helper=STAGE/'demo_price_evidence_v1.py'
spec=importlib.util.spec_from_file_location(module_name,helper)
module=importlib.util.module_from_spec(spec)
sys.modules[module_name]=module
spec.loader.exec_module(module)
suite=unittest.TestSuite()
names=['test_demo_price_evidence_v1.py','test_demo_price_evidence_capacity_health_v1.py',
       'test_successor_demo_quotes_v2.py','test_successor_protection_v2.py',
       'test_successor_protection_lot_v2.py','test_successor_full_consumer_v2.py',
       'test_successor_consumer_batch_v2.py','test_successor_management_steps_v2.py']
for name in names:
    path=STAGE/name if name.startswith('test_demo_price_evidence') else ROOT/'execution_layer_v4/tests'/name
    spec=importlib.util.spec_from_file_location('capacity_test_'+path.stem,path)
    test=importlib.util.module_from_spec(spec);spec.loader.exec_module(test)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(test))
result=unittest.TextTestRunner(verbosity=1).run(suite)
receipt=dict(tests_run=result.testsRun,failures=len(result.failures),errors=len(result.errors),
             skipped=len(result.skipped),network_connect_denied=True,
             helper_sha256=hashlib.sha256(helper.read_bytes()).hexdigest(),
             test_sha256={n:hashlib.sha256((STAGE/n).read_bytes()).hexdigest()
                          for n in names if n.startswith('test_demo_price_evidence')})
(STAGE/'tests.json').write_text(json.dumps(receipt,indent=2))
print(json.dumps(receipt))
if not result.wasSuccessful() or result.skipped:raise SystemExit(1)
