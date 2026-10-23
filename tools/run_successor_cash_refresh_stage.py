import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
if sys.argv[1:]==['--tests']:
    import unittest
    suite=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_entry_cash_identity','tools.test_successor_current_loss_delta'])
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
elif sys.argv[1]=='--capture':
    sys.argv.pop(1)
    from tools.capture_successor_current_loss_delta import main
    main()
elif sys.argv[1]=='--analyze':
    sys.argv.pop(1)
    from tools.analyze_successor_current_cash_refresh import main
    main()
