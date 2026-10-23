"""Bounded cold-stage replay; no trading authority."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,'.')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
import research_lab.cpc_successor_v1 as source_package
source_package.__path__=['/tmp/successor_impulse_origin_20261010/research_lab/cpc_successor_v1',*source_package.__path__]
suite=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_prior_level_trading')
if not unittest.TextTestRunner().run(suite).wasSuccessful():raise SystemExit(1)
from tools.analyze_successor_prior_level_trading import main
s=Path('/tmp/successor_impulse_origin_20261010')
sys.argv=['prior_level','--inventory',str(s/'successor_native_selection_actual170_20261011_v1.json'),
    '--cache',str(s/'successor_native_geometry_ohlc_20261011_v1.json.gz'),
    '--baseline',str(s/'successor_native_geometry_paths_20261011_v1.json'),
    '--risk',str(s/'successor_same_asof_risk_204_20261011_v2.json'),
    '--prefix-dir',str(s),'--output',str(s/'successor_prior_level_trading_20261011_v2.json')]
main()
