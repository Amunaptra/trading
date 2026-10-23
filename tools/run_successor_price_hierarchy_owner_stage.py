from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
import research_lab.cpc_successor_v1
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),
                                     *research_lab.cpc_successor_v1.__path__]
if '--tests' in sys.argv:
    import unittest
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in (
        'tools.test_successor_price_hierarchy_owner','tools.test_successor_setup_hierarchy',
        'tools.test_successor_setup_owner_v3'))
    result=unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
else:
    if '--cohort' in sys.argv:
        sys.argv.remove('--cohort')
        from tools.replay_successor_price_owner_cohort import main
    else:
        from tools.replay_successor_price_hierarchy_owner import main
    main()
