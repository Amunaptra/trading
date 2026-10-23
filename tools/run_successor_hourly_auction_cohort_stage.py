"""Stage namespace overlay, never copy research code into live import paths."""
from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
import research_lab.cpc_successor_v1
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*research_lab.cpc_successor_v1.__path__]
from tools.analyze_successor_hourly_auction_cohort import main

if __name__=='__main__':
    if sys.argv[1:]==['--tests']:
        import unittest
        names=('tools.test_successor_hourly_auction_paths','tools.test_successor_hourly_auction_observer',
            'tools.test_successor_hourly_failed_auction','tools.test_successor_peer_direction_information',
            'tools.test_successor_price_hierarchy_owner','tools.test_successor_setup_hierarchy','tools.test_successor_setup_owner_v3',
            'tools.test_successor_hourly_auction_oracle')
        suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in names)
        result=unittest.TextTestRunner().run(suite)
        if not result.wasSuccessful() or result.testsRun!=89 or result.skipped:
            raise ValueError('all89_tests_required')
    elif sys.argv[1:2]==['--verify']:
        sys.argv.pop(1)
        from tools.verify_successor_hourly_auction_discovery import main as verify
        verify()
    else:
        main()
