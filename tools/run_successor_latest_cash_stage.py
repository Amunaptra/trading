import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
if sys.argv[1:2] in (['--eleven'],['--eleven-tests'],['--native-trace'],['--reference-contract-tests'],['--native-trace-tests'],['--price-reference-tests'],['--price-reference-probe'],['--price-planner-tests'],['--price-comparison'],['--whole-price-replay'],['--whole-price-tests'],['--owner-controls'],['--signal-price-paths'],['--signal-price-tests']):
    import research_lab.cpc_successor_v1
    research_lab.cpc_successor_v1.__path__=['/tmp/successor_impulse_origin_20261010/research_lab/cpc_successor_v1',*research_lab.cpc_successor_v1.__path__]
if sys.argv[1:2]==['--exit-rule-scale']:
    sys.argv.pop(1)
    from tools.probe_successor_exit_rule_scale import main
    main()
elif sys.argv[1:2]==['--exit-policy-snapshot']:
    sys.argv.pop(1)
    from tools.capture_successor_exit_policy import main
    main()
elif sys.argv[1:2]==['--exit-economics']:
    sys.argv.pop(1)
    from tools.analyze_successor_realized_exit_economics import main
    main()
elif sys.argv[1:]==['--exit-economics-tests']:
    import unittest
    names=['tools.test_successor_realized_exit_economics','tools.test_successor_latest_cash_execution',
        'tools.test_successor_entry_cash_identity']
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(names))
    if not result.wasSuccessful() or result.testsRun!=23 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--current-cash-snapshot']:
    sys.argv.pop(1)
    from tools.capture_successor_current_loss_delta import main
    main()
elif sys.argv[1:]==['--signal-price-tests']:
    import unittest
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_signal_price_paths'))
    if not result.wasSuccessful() or result.testsRun!=4 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--signal-price-paths']:
    sys.argv.pop(1)
    from tools.analyze_successor_signal_price_paths import main
    main()
elif sys.argv[1:2]==['--owner-controls']:
    sys.argv.pop(1)
    from tools.inspect_successor_owned_price_structure import main
    main()
elif sys.argv[1:]==['--whole-price-tests']:
    import os,unittest
    os.environ['SUCCESSOR_PRICE_REPLAY_FIXTURE']='/tmp/successor_impulse_origin_20261010/successor_six_clock_all_price_inputs_20261014_v1.json'
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_six_clock_price_replay'))
    if not result.wasSuccessful() or result.testsRun!=6 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--whole-price-replay']:
    sys.argv.pop(1)
    from tools.replay_successor_six_clock_price_owners import main
    main()
elif sys.argv[1:]==['--context-index-tests']:
    import os,unittest
    os.environ['SUCCESSOR_CONTEXT_FIXTURE']='/tmp/successor_impulse_origin_20261010/successor_six_clock_original_contexts_20261014_v1.json'
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_original_context_index'))
    if not result.wasSuccessful() or result.testsRun!=6 or result.skipped:raise SystemExit(1)
elif sys.argv[1:]==['--price-planner-tests']:
    import os
    os.environ['SUCCESSOR_PRICE_COMPARISON_FIXTURE']='/tmp/successor_impulse_origin_20261010'
    os.environ['SUCCESSOR_PRICE_COMPARISON_POLICY']='/tmp/successor_impulse_origin_20261010/research_lab/config/cpc_successor_price_owned_research_v3.json'
    import unittest
    names=['tools.test_successor_price_owned_entry_planner','tools.test_successor_price_reference_store',
        'tools.test_successor_price_hierarchy_owner','tools.test_successor_entry_window_contract_v3',
        'tools.test_successor_price_owned_comparison']
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(names))
    if not result.wasSuccessful() or result.testsRun!=51 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--price-comparison']:
    sys.argv.pop(1)
    from tools.analyze_successor_price_owned_comparison import main
    main()
elif sys.argv[1:2]==['--price-reference-probe']:
    sys.argv.pop(1)
    from tools.probe_successor_price_reference_trace import main
    main()
elif sys.argv[1:]==['--price-reference-tests']:
    import unittest
    names=['tools.test_successor_price_reference_store','tools.test_successor_price_hierarchy_owner','tools.test_successor_entry_window_contract_v3']
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(names))
    if not result.wasSuccessful() or result.testsRun!=35 or result.skipped:raise SystemExit(1)
elif sys.argv[1:]==['--native-trace-tests']:
    import os,unittest
    os.environ['SUCCESSOR_NATIVE_TRACE_FIXTURE']='/tmp/successor_impulse_origin_20261010/successor_delayed_native_trace_20261013_v1.json'
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_delayed_native_trace'))
    if not result.wasSuccessful() or result.testsRun!=6 or result.skipped:raise SystemExit(1)
elif sys.argv[1:]==['--reference-contract-tests']:
    import unittest
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_entry_window_contract_v3'))
    if not result.wasSuccessful() or result.testsRun!=10 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--native-trace']:
    sys.argv.pop(1)
    from tools.analyze_successor_delayed_native_trace import main
    main()
elif sys.argv[1:]==['--eleven-tests']:
    import os,unittest
    os.environ['SUCCESSOR_ELEVEN_SOURCE_FIXTURE']='/tmp/successor_impulse_origin_20261010/successor_eleven_sources_20261013_v1.json'
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_eleven_sources'))
    if not result.wasSuccessful() or result.testsRun!=6 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--eleven']:
    sys.argv.pop(1)
    from tools.analyze_successor_eleven_sources import main
    main()
elif sys.argv[1:]==['--tests']:
    import unittest
    names=['tools.test_successor_latest_cash_execution','tools.test_successor_entry_cash_identity','tools.test_successor_current_loss_delta',
        'tools.test_successor_short_cluster','tools.test_successor_same_clock_controls']
    suite=unittest.defaultTestLoader.loadTestsFromNames(names)
    result=unittest.TextTestRunner().run(suite)
    if not result.wasSuccessful() or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--capture']:
    sys.argv.pop(1)
    from tools.capture_successor_current_loss_delta import main
    main()
elif sys.argv[1:2]==['--timing']:
    sys.argv.pop(1)
    from tools.analyze_successor_natural_read_timing import main
    main()
elif sys.argv[1:2]==['--cluster']:
    sys.argv.pop(1)
    from tools.analyze_successor_short_cluster import main
    main()
elif sys.argv[1:2]==['--controls']:
    sys.argv.pop(1)
    from tools.analyze_successor_same_clock_controls import main
    main()
else:
    from tools.analyze_successor_latest_cash_execution import main
    main()
