from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
if '--tests' in sys.argv:
    import unittest
    run=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName(
        'tools.test_successor_consumer_gap_journal'))
    if not run.wasSuccessful():raise SystemExit(1)
else:
    from tools.audit_successor_consumer_gap_journal import main
    main()
