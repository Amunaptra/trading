"""Load pure research source from staging, never production authority."""
from pathlib import Path
import sys
import unittest

if __name__=='__main__':
    import research_lab.cpc_successor_v1 as package
    package.__path__.insert(0,str(Path('/tmp/successor_semantic_contract_stage/research_lab/cpc_successor_v1')))
    suite=unittest.defaultTestLoader.loadTestsFromNames(
        ['tools.test_successor_seed_boundaries','tools.test_successor_boundary_payoff'])
    result=unittest.TextTestRunner().run(suite)
    sys.exit(not result.wasSuccessful())
