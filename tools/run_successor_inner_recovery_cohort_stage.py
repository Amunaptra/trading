"""Isolated cold namespace for tests or retained-cohort replay."""
import sys
import unittest
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
import research_lab.cpc_successor_v1 as package
package.__path__=['/tmp/successor_impulse_origin_20261010/research_lab/cpc_successor_v1',*package.__path__]
if sys.argv[1:]==['--tests']:
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name) for name in
        ('tools.test_successor_inner_recovery','tools.test_successor_inner_recovery_owner'))
    sys.exit(not unittest.TextTestRunner().run(suite).wasSuccessful())
from tools.analyze_successor_inner_recovery_cohort import main
main()
