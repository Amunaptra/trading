"""Run archived engineering tools without installing any canonical code."""
from pathlib import Path
import sys
import tools

tools.__path__=[str(Path(__file__).resolve().parent),*tools.__path__]

if '--recovery-child' in sys.argv:
    from tools.test_successor_parallel_demo import recovery_child,ROOT
    recovery_child(ROOT,Path(sys.argv[2]),Path(sys.argv[3]))
elif '--safety-tests' in sys.argv:
    import unittest
    suite=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_parallel_demo_safety')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or result.testsRun!=38:raise SystemExit(1)
else:
    from tools.test_successor_parallel_demo import main
    main()
