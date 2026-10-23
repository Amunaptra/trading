import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
if sys.argv[1:]==['--tests']:
    import unittest
    from tools import test_successor_minute_timing
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(test_successor_minute_timing))
    if not result.wasSuccessful():raise SystemExit(1)
else:
    from tools.analyze_successor_minute_timing import main
    main()
