"""Run ONLY staged lifecycle tests; do not import the staged production worker."""
import hashlib
from pathlib import Path
import sys
import unittest
if __name__=='__main__':
    import research_lab.cpc_successor_v1 as package
    stage=Path('/tmp/successor_setup_lifecycle_v3/research_lab/cpc_successor_v1')
    package.__path__.insert(0,str(stage))
    print('STAGED_SOURCE_SHA256='+hashlib.sha256((stage/'setup_lifecycle_v3.py').read_bytes()).hexdigest())
    suite=unittest.defaultTestLoader.discover(str(stage/'tests'),pattern='test_setup_lifecycle_v3.py')
    result=unittest.TextTestRunner().run(suite)
    sys.exit(not result.wasSuccessful())
