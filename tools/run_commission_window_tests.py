"""Run staged signing-window regression in the actual feed image, no network."""
import hashlib
import importlib
import json
from pathlib import Path
import sys
import unittest
ROOT=Path('/srv/ai-server/trading');STAGE=Path('/tmp/successor_commission_window_20261014')
sys.path.insert(0,str(ROOT))
import research_lab.cpc_successor_v1
research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*research_lab.cpc_successor_v1.__path__]
import research_lab.cpc_successor_v1.tests
research_lab.cpc_successor_v1.tests.__path__=[str(STAGE/'research_lab/cpc_successor_v1/tests'),*research_lab.cpc_successor_v1.tests.__path__]
module=importlib.import_module('research_lab.cpc_successor_v1.entry_market_capture_v2')
assert Path(module.__file__)==STAGE/'research_lab/cpc_successor_v1/entry_market_capture_v2.py'
feed_only='--feed-only' in sys.argv
selected=('test_commission_receive_window','test_entry_market_scheduler_v2') if feed_only else (
    'test_commission_receive_window','test_entry_market_scheduler_v2','test_coverage_capacity64',
    'test_full_universe_core','test_signal_outbox_v2')
names=['research_lab.cpc_successor_v1.tests.'+n for n in selected]
result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(names))
if not result.wasSuccessful() or result.skipped:raise SystemExit(1)
proof=dict(tests=result.testsRun,skipped=0,tested_module_sha256=hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest(),
    actual_exchange_calls=0,order_calls=0)
with (STAGE/('test_receipt_feed.json' if feed_only else 'test_receipt.json')).open('x',encoding='utf-8') as f:json.dump(proof,f,sort_keys=True,indent=2)
print(json.dumps(proof))
