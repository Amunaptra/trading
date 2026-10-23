"""Linux-only isolated contract verification, no financial test invocation."""
from pathlib import Path
import json
import sys
import unittest
import tools

tools.__path__ = [str(Path(__file__).resolve().parent), *tools.__path__]
names = ['tools.test_successor_partial_probe_cleanup',
         'tools.test_profile_successor_capacity_demo',
         'tools.test_successor_parallel_demo_safety',
         'tools.test_successor_final_read_recovery',
         'tools.test_successor_engineering_schedule']
suite = unittest.defaultTestLoader.loadTestsFromNames(names)
result = unittest.TextTestRunner(verbosity=2).run(suite)
proof = dict(tests=result.testsRun, skips=len(result.skipped),
             passed=result.wasSuccessful() and result.testsRun == 61 and not result.skipped,
             financial_test_invoked=False, actual_partial_exit_proven=False)
print(json.dumps(proof), flush=True)
raise SystemExit(0 if proof['passed'] else 1)
