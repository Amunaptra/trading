"""Explicit Linux staging runner; imports no financial worker or credentials."""
from pathlib import Path
import hashlib
import sys
import unittest

if __name__=='__main__':
    import research_lab.cpc_successor_v1 as package
    root=Path('/tmp/successor_semantic_contract_stage')
    package.__path__.insert(0,str(root/'research_lab/cpc_successor_v1'))
    print('STAGED_PLANNER_SHA256='+hashlib.sha256((root/'tmp/successor_semantic_contract/entry_window_v2.py').read_bytes()).hexdigest())
    suite=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_semantic_planner','tools.test_successor_semantic_legacy_regressions','tools.test_successor_semantic_transfer','tools.test_successor_setup_owner_v3','tools.test_successor_owned_planner'])
    result=unittest.TextTestRunner().run(suite)
    sys.exit(not result.wasSuccessful())
