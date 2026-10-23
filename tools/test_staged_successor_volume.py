"""Linux pure stage test; no websocket/client/credential initialization."""
from pathlib import Path
import sys
import unittest

if __name__=='__main__':
    import research_lab.cpc_successor_v1 as package
    package.__path__.insert(0,str(Path('/tmp/successor_semantic_contract_stage/research_lab/cpc_successor_v1')))
    tests=unittest.defaultTestLoader.loadTestsFromNames(
        ['tools.test_successor_bar_volume_v3','tools.test_successor_local_target_space','tools.test_successor_volume_ingestion'])
    result=unittest.TextTestRunner().run(tests)
    sys.exit(not result.wasSuccessful())
