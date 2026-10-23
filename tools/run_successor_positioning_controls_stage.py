import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
if sys.argv[1:]==['--tests']:
    import unittest
    suite=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_positioning_controls','tools.test_successor_positioning_availability'])
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
else:
    from tools.analyze_successor_positioning_controls import main
    main()
