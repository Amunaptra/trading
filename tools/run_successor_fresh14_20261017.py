"""Run existing cold attribution against the next complete closure delta."""
import json
from pathlib import Path
import sys
from collections import Counter
from decimal import Decimal

sys.path.insert(0, '/tmp/successor_cash_contract_20261016')
import tools
tools.__path__.append('/tmp/successor_impulse_origin_20261010/tools')
from tools.analyze_successor_fresh_closure_attribution import main

stage = Path('/tmp/successor_impulse_origin_20261010')
output = stage / 'successor_fresh_closure_attribution_20261017_v1.json'
sys.argv = ['attribution', '--snapshot', str(stage / 'successor_current_loss_delta_20261017_v1.json'),
            '--baseline', str(stage / 'successor_same_asof_risk_204_20261011_v2.json'),
            '--previous', str(stage / 'successor_current_loss_delta_20261016T1350_v1.json'),
            '--output', str(output)]
main()
result = json.loads(output.read_text())
for side in ('long', 'short'):
    rows = [r for r in result['rows'] if r['side'] == side]
    print(json.dumps(dict(side=side, count=len(rows), outcomes=dict(Counter(r['outcome'] for r in rows)),
                          gross=str(sum((Decimal(r['gross']) for r in rows), Decimal(0))),
                          fees=str(sum((Decimal(r['commission']) for r in rows), Decimal(0))),
                          net=str(sum((Decimal(r['net']) for r in rows), Decimal(0))))))
for row in result['rows']:
    print(json.dumps({k: row[k] for k in ('symbol', 'side', 'outcome', 'net', 'stop_cash_deviation_usdt')}))
