"""Run cold probe with existing dependencies; no runtime code replacement."""
import os
from pathlib import Path
import sys
import unittest

ROOT=Path(os.environ.get('SUCCESSOR_PROBE_ROOT','/mnt/SlotEng/Project/trading'))
STAGE=Path(os.environ.get('SUCCESSOR_PROBE_STAGE','/tmp/successor_impulse_origin_20261010'))
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]

if sys.argv[1:]==['--tests']:
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_path_probability'))
    sys.exit(not result.wasSuccessful())
from tools.diagnose_successor_path_probability import main
main()
