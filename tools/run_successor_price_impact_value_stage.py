"""Stage-only namespace runner; native dependencies unchanged."""
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
if sys.argv[1:]==['--tests']:
    import unittest
    from tools import test_successor_price_impact_value,test_successor_price_impact_value_verifier
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m)
        for m in (test_successor_price_impact_value,test_successor_price_impact_value_verifier))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
else:
    from tools.diagnose_successor_price_impact_value import main
    main()
