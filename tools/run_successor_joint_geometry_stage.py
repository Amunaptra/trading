import sys
from pathlib import Path
import unittest
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
STAGE=Path('/tmp/successor_impulse_origin_20261010')
tools.__path__=[str(STAGE/'tools'),*tools.__path__]


def main():
    suite=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_joint_geometry')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    from tools.analyze_successor_joint_geometry import run
    run(STAGE,STAGE/'successor_joint_geometry_20261012_v2.json')


if __name__=='__main__':main()
