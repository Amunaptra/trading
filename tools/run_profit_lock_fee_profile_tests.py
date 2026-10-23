"""No-network tests against the staged manager in the production image."""
import hashlib
import importlib
import json
from pathlib import Path
import sys
import unittest

ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/successor_exit_fee_20261014')
sys.path[:0]=[str(ROOT),str(ROOT/'execution_layer_v4/src')]
import execution_layer_v4
execution_layer_v4.__path__=[str(STAGE/'execution_layer_v4'),*execution_layer_v4.__path__]
import execution_layer_v4.tests
execution_layer_v4.tests.__path__=[str(STAGE/'execution_layer_v4/tests'),*execution_layer_v4.tests.__path__]
manager=importlib.import_module('execution_layer_v4.profit_lock_mirror_once')
assert Path(manager.__file__)==STAGE/'execution_layer_v4/profit_lock_mirror_once.py'
names=['execution_layer_v4.tests.'+n for n in ('test_profit_lock_fee_profile','test_profit_lock_read_preparation',
    'test_profit_lock_mirror_tp2_fail_open','test_successor_management_steps_v2')]
result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(names))
if not result.wasSuccessful() or result.testsRun!=37 or result.skipped:raise SystemExit(1)
proof=dict(tests=result.testsRun,skipped=0,network_calls=False,
    tested_module_sha256=hashlib.sha256(Path(manager.__file__).read_bytes()).hexdigest())
with (STAGE/'test_receipt.json').open('x',encoding='utf-8') as f:json.dump(proof,f,sort_keys=True,indent=2)
print(json.dumps(proof))
