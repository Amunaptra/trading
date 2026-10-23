import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
import research_lab.cpc_successor_v1 as p
p.__path__=['/tmp/successor_impulse_origin_20261010/research_lab/cpc_successor_v1',*p.__path__]
if sys.argv[1:]==['--tests']:
    import unittest
    suite=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_context_expectancy',
        'tools.test_successor_context_expectancy_model'])
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
elif sys.argv[1]=='--model':
    sys.argv.pop(1)
    from tools.model_successor_context_expectancy import main
    main()
else:
    from tools.build_successor_context_expectancy_dataset import main
    main()
