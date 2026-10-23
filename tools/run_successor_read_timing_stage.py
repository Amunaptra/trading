"""Load ONLY staged Consumer for fake-gateway regression; ROOT untouched."""
import importlib.util
import sys
from pathlib import Path
import unittest
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import execution_layer_v4
name='execution_layer_v4.successor_demo_consumer_v2'
spec=importlib.util.spec_from_file_location(name,STAGE/'execution_layer_v4/successor_demo_consumer_v2.py')
module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
execution_layer_v4.successor_demo_consumer_v2=module
import execution_layer_v4.tests
execution_layer_v4.tests.__path__=[str(STAGE/'execution_layer_v4/tests'),*execution_layer_v4.tests.__path__]
names=['execution_layer_v4.tests.'+n for n in ('test_successor_read_timing_v2','test_successor_full_prefetch_v2',
    'test_successor_consumer_parallel_v2','test_successor_consumer_batch_v2','test_successor_shared_rules_v2',
    'test_successor_entry_safety_independent_v2','test_successor_full_consumer_v2')]
result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(names))
if not result.wasSuccessful() or result.testsRun!=50 or result.skipped:raise SystemExit(1)
