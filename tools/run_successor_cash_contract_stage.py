"""Cold overlay only; preserve original October10 helper copies."""
import sys
sys.path.insert(0, '/mnt/SlotEng/Project/trading')
import tools
tools.__path__ = ['/tmp/successor_cash_contract_20261016/tools',
                 '/tmp/successor_impulse_origin_20261010/tools', *tools.__path__]
if sys.argv[1:] == ['--tests']:
    import unittest
    suite = unittest.defaultTestLoader.loadTestsFromNames([
        'tools.test_successor_exit_cash_identity', 'tools.test_successor_fresh_closure_attribution'])
    if not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit(1)
else:
    from tools.analyze_successor_fresh_closure_attribution import main
    main()
