"""Isolated NAS test/replay entrypoint; no deployment or exchange IO."""
import sys
import unittest
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]

if '--test' in sys.argv:
    suite=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_fresh_price_response')
    sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())

from tools.verify_successor_fresh_price_response import main
main()
