import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
import research_lab.cpc_successor_v1 as package
package.__path__=['/tmp/successor_impulse_origin_20261010/research_lab/cpc_successor_v1',*package.__path__]
if sys.argv[1:]==['--tests']:
    import unittest
    from tools import test_successor_latest_contexts,test_successor_midnight_tail,test_successor_verified_prefix_tail
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m) for m in
        (test_successor_latest_contexts,test_successor_midnight_tail,test_successor_verified_prefix_tail))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
else:
    from tools.analyze_successor_latest_contexts import main
    main()
