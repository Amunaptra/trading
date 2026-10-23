"""Read-only staged cash analysis; no production module replacement."""
from pathlib import Path
import sys
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]

if sys.argv[1:2] in (['--post-reload-cohort'],['--post-reload-tests'],['--context-counterfactual'],['--context-counterfactual-tests'],['--matched-rule-controls'],['--matched-rule-control-tests']):
    import research_lab.cpc_successor_v1
    research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*research_lab.cpc_successor_v1.__path__]

if sys.argv[1:2]==['--matched-rule-controls']:
    sys.argv.pop(1)
    from tools.analyze_successor_matched_rule_controls import main
    main()
elif sys.argv[1:]==['--matched-rule-control-tests']:
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_matched_rule_controls'))
    if not result.wasSuccessful() or result.testsRun!=6 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--context-counterfactual']:
    sys.argv.pop(1)
    from tools.analyze_successor_context_counterfactual import main
    main()
elif sys.argv[1:]==['--context-counterfactual-tests']:
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(
        ['tools.test_successor_context_counterfactual','tools.test_successor_context_arrival','tools.test_successor_bracket_bounds']))
    if not result.wasSuccessful() or result.testsRun!=13 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--post-reload-cohort']:
    sys.argv.pop(1)
    from tools.analyze_successor_post_reload_cohort import main
    main()
elif sys.argv[1:]==['--post-reload-tests']:
    import os
    os.environ['SUCCESSOR_POST_RELOAD_FIXTURES']=str(STAGE)
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_post_reload_cohort'))
    if not result.wasSuccessful() or result.testsRun!=5 or result.skipped:raise SystemExit(1)
elif sys.argv[1:2]==['--entry-minute-bounds']:
    sys.argv.pop(1)
    from tools.analyze_successor_entry_minute_bounds import main
    main()
elif sys.argv[1:]==['--entry-minute-bound-tests']:
    import unittest
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_entry_minute_bounds'))
    if not result.wasSuccessful() or result.testsRun!=4 or result.skipped:raise SystemExit(1)
elif sys.argv[1:]==['--change-epoch-tests']:
    import os
    os.environ['SUCCESSOR_EPOCH_FIXTURES']=str(STAGE)
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_change_epochs'))
    if result.testsRun!=5 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
elif sys.argv[1:2]==['--change-epochs']:
    sys.argv.pop(1)
    from tools.analyze_successor_change_epochs import main
    main()
elif sys.argv[1:2] in (['--stop-anchor-analysis'],['--stop-anchor-tests']):
    mode=sys.argv.pop(1)
    import research_lab.cpc_successor_v1
    research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*research_lab.cpc_successor_v1.__path__]
    if mode=='--stop-anchor-tests':
        import os
        os.environ['SUCCESSOR_STOP_ANCHOR_FIXTURES']=str(STAGE)
        result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_stop_anchor_pair'))
        if result.testsRun!=6 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
    else:
        from tools.analyze_successor_stop_anchor_pair import main
        main()
elif sys.argv[1:]==['--causal-breadth-tests']:
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_causal_breadth'))
    if result.testsRun!=6 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
elif sys.argv[1:2]==['--causal-breadth-analysis']:
    sys.argv.pop(1)
    from tools.analyze_successor_causal_breadth import main
    main()
elif sys.argv[1:2]==['--opportunity-stage-analysis']:
    sys.argv.pop(1)
    from tools.analyze_successor_opportunity_stages import main
    main()
elif sys.argv[1:]==['--opportunity-stage-tests']:
    import os
    os.environ['SUCCESSOR_STAGE_FIXTURES']=str(STAGE)
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_opportunity_stages'))
    if result.testsRun!=6 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
elif sys.argv[1:2] in (['--opportunity-analysis'],['--opportunity-tests']):
    mode=sys.argv.pop(1)
    import research_lab.cpc_successor_v1
    research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*research_lab.cpc_successor_v1.__path__]
    if mode=='--opportunity-tests':
        import os
        os.environ['SUCCESSOR_OPPORTUNITY_FIXTURE']=str(STAGE/'successor_opportunity_cohort_20261014_v1.json')
        result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromNames(
            ['tools.test_successor_opportunity_cohort','tools.test_successor_opportunity_index']))
        if result.testsRun!=10 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
    else:
        from tools.analyze_successor_opportunity_cohort import main
        main()
elif sys.argv[1:2]==['--demo-followthrough']:
    sys.argv.pop(1)
    from tools.analyze_successor_demo_followthrough import main
    main()
elif sys.argv[1:]==['--demo-followthrough-tests']:
    import os
    os.environ['SUCCESSOR_FOLLOWTHROUGH_FIXTURES']=str(STAGE)
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_demo_followthrough'))
    if result.testsRun!=7 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
elif sys.argv[1:2] in (['--source-analysis'],['--source-tests'],['--followup-source-tests']):
    mode=sys.argv.pop(1)
    import research_lab.cpc_successor_v1
    research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*research_lab.cpc_successor_v1.__path__]
    if mode=='--followup-source-tests':
        import os
        os.environ['SUCCESSOR_FOLLOWUP_FIXTURES']=str(STAGE)
        result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_followup_sources'))
        if result.testsRun!=3 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
    elif mode=='--source-tests':
        import os
        os.environ['SUCCESSOR_ELEVEN_SOURCE_FIXTURE']=str(STAGE/'successor_eleven_sources_20261013_v1.json')
        result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_joint_sources'))
        if result.testsRun!=5 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
    else:
        from tools.analyze_successor_joint_sources import main
        main()
elif sys.argv[1:]==['--tests']:
    result=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_joint_cash_contract'))
    if result.testsRun!=4 or result.skipped or not result.wasSuccessful():raise SystemExit(1)
else:
    from tools.analyze_successor_joint_cash_contract import main
    main()
