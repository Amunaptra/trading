"""NAS cold-stage replay; no live code or financial writes."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, '.')
import tools
tools.__path__ = ['/tmp/successor_impulse_origin_20261010/tools', *tools.__path__]

stage = Path('/tmp/successor_impulse_origin_20261010')
suite = unittest.defaultTestLoader.loadTestsFromNames([
    'tools.test_successor_level_entry_pair', 'tools.test_successor_native_geometry_paths'])
if not unittest.TextTestRunner().run(suite).wasSuccessful():
    raise SystemExit(1)
from tools.diagnose_successor_level_entry_pair import main
sys.argv = ['cold_replay',
    '--inventory', str(stage/'successor_native_selection_actual170_20261011_v1.json'),
    '--cache', str(stage/'successor_native_geometry_ohlc_20261011_v1.json.gz'),
    '--baseline', str(stage/'successor_native_geometry_paths_20261011_v1.json'),
    '--contract', str(stage/'successor_level_entry_pair_contract_20261011.md'),
    '--output', str(stage/'successor_level_entry_pair_20261011_v2.json')]
main()
