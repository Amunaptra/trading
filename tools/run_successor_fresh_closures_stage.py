import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
if sys.argv[1:]==['--tests']:
    import unittest
    suite=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_fresh_closure_attribution')
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
else:
    from tools.analyze_successor_fresh_closure_attribution import main
    main()
