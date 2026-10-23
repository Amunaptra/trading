import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
import unittest
suite=unittest.defaultTestLoader.loadTestsFromNames([
    'tools.test_successor_minute_timing','tools.test_successor_minute_timing_summary'])
if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
