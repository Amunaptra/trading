"""Fake exchange integration against both staged runtime modules; no live writes."""
import argparse
import importlib.util
import os
import sys
from pathlib import Path
import unittest

parser=argparse.ArgumentParser()
parser.add_argument('--root',type=Path,default=Path('/mnt/SlotEng/Project/trading'))
parser.add_argument('--stage',type=Path,default=Path('/tmp/successor_impulse_origin_20261010'))
parser.add_argument('--require-duckdb',action='store_true')
args=parser.parse_args()
os.chdir(args.root)
sys.path.insert(0,str(args.root))
import execution_layer_v4
import execution_layer_v4.src
for name,relative,parent,attribute in (
    ('execution_layer_v4.src.successor_batch_v2','execution_layer_v4/src/successor_batch_v2.py',execution_layer_v4.src,'successor_batch_v2'),
    ('execution_layer_v4.successor_demo_consumer_v2','execution_layer_v4/successor_demo_consumer_v2.py',execution_layer_v4,'successor_demo_consumer_v2')):
    spec=importlib.util.spec_from_file_location(name,args.stage/relative)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    setattr(parent,attribute,module)
import execution_layer_v4.tests
execution_layer_v4.tests.__path__=[str(args.stage/'execution_layer_v4/tests'),*execution_layer_v4.tests.__path__]
names=['execution_layer_v4.tests.'+n for n in (
    'test_successor_ready_cohort_integration_v2','test_successor_read_timing_v2',
    'test_successor_full_prefetch_v2','test_successor_consumer_parallel_v2',
    'test_successor_consumer_batch_v2','test_successor_shared_rules_v2',
    'test_successor_entry_safety_independent_v2','test_successor_full_consumer_v2',
    'test_successor_dispatch_v2','test_successor_reservations_v2')]
result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(names))
allowed_skip='DuckDB absent on local Python; full test required in live image'
if (not result.wasSuccessful() or result.testsRun!=100
        or args.require_duckdb and result.skipped
        or any(reason!=allowed_skip for _,reason in result.skipped)):
    raise SystemExit(1)
