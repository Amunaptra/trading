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
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName(
        'tools.test_successor_peer_direction_information'))
    if not result.wasSuccessful():raise SystemExit(1)
else:
    from tools.analyze_successor_peer_direction_information import main
    main()
