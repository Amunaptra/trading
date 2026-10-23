"""Stage-only import overlay: no deployment or execution authority."""
from pathlib import Path
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0, str(ROOT))
import tools
import research_lab.cpc_successor_v1
tools.__path__ = [str(STAGE/'tools'), *tools.__path__]
research_lab.cpc_successor_v1.__path__ = [str(STAGE/'research_lab/cpc_successor_v1'),
                                        *research_lab.cpc_successor_v1.__path__]
if '--initial' in sys.argv:
    sys.argv.remove('--initial')
    from tools.verify_successor_one_initial_cross import main
    main()
elif '--tests' in sys.argv:
    import unittest
    suite = unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_latest_source_reset')
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
else:
    from tools.analyze_successor_latest_source_reset import main
    main()
