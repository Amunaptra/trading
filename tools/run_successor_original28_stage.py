"""Test cold source overlay without publishing its research modules live."""
import os
import sys
import unittest
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_cash_contract_20261016/tools',
               '/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
import research_lab.cpc_successor_v1 as research
research.__path__=['/tmp/successor_impulse_origin_20261010/research_lab/cpc_successor_v1',*research.__path__]
os.environ['SUCCESSOR_FRESH28_FIXTURES']='/tmp/successor_cash_contract_20261016'
os.environ['SUCCESSOR_FRESH28_SNAPSHOT_DIR']='/tmp/successor_impulse_origin_20261010'
os.environ['SUCCESSOR_ENTRY_POLICY']='/mnt/SlotEng/Project/trading/research_lab/config/cpc_successor_entry_window_v2.json'
os.environ['SUCCESSOR_FOLLOWUP_FIXTURES']='/tmp/successor_impulse_origin_20261010'
suite=unittest.defaultTestLoader.loadTestsFromNames(['tools.test_successor_fresh28_sources',
                                                  'tools.test_successor_source_order_contract'])
if not unittest.TextTestRunner().run(suite).wasSuccessful():
    raise SystemExit(1)
