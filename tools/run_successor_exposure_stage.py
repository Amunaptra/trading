"""Run bounded exposure checks from cold staging, not installed runtime."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,'.')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
suite=unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_observed_exposure')
if not unittest.TextTestRunner().run(suite).wasSuccessful():raise SystemExit(1)
from tools.analyze_successor_observed_exposure import main
stage=Path('/tmp/successor_impulse_origin_20261010')
sys.argv=['exposure','--input',str(stage/'successor_same_asof_risk_204_20261011_v2.json'),
    '--output',str(stage/'successor_observed_exposure_20261011_v1.json')]
main()
