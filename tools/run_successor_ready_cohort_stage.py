"""Cold coordinator tests only; no production Consumer wiring."""
import sys
from pathlib import Path
import unittest
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
if sys.argv[1:2]==['--analyze']:
    sys.argv.pop(1)
    from tools.analyze_successor_natural_read_timing import main
    main()
else:
    suite=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_ready_cohort')
    result=unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful() or result.testsRun!=7 or result.skipped:raise SystemExit(1)
