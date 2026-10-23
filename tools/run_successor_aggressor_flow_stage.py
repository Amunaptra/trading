"""Offline candidate tests and bounded parity proof, no live code deployment."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT=Path('/mnt/SlotEng/Project/trading') if sys.platform!='win32' else Path(__file__).resolve().parents[1]
STAGE=Path('/tmp/successor_impulse_origin_20261010') if sys.platform!='win32' else ROOT
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
import research_lab.cpc_successor_v1 as package
package.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*package.__path__]


def main():
    suite=unittest.defaultTestLoader.loadTestsFromNames([
        'tools.test_successor_aggressor_flow',
        'research_lab.cpc_successor_v1.tests.test_public_5m_feed_v2'])
    outcome=unittest.TextTestRunner(verbosity=2).run(suite)
    if not outcome.wasSuccessful():raise SystemExit(1)
    from research_lab.cpc_successor_v1 import public_5m_feed_v2 as legacy
    from research_lab.cpc_successor_v1 import public_5m_flow_adapter_v1 as candidate
    from research_lab.cpc_successor_v1.aggressor_flow_v1 import flow_evidence
    from research_lab.cpc_successor_v1.entry_admission_v2 import _bounded_row
    from research_lab.cpc_successor_v1.tests import test_public_5m_feed_v2 as fixtures
    payload=fixtures.PublicFeedTests().ws(v='10',q='1010',V='6',Q='606',n=10)
    row=candidate.closed_ws_receipt(payload,symbol='AAAUSDT',received_at_ms=300150)
    projected={k:v for k,v in row.items() if k!='aggressor_flow'}
    if projected!=legacy.closed_ws_receipt(payload,symbol='AAAUSDT',received_at_ms=300150):
        raise ValueError('price_projection_changed')
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    pin=hashlib.sha256(native.read_bytes()).hexdigest()
    if sys.platform!='win32' and pin!='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224':
        raise ValueError('native_drift')
    result=dict(tests=outcome.testsRun,failures=0,price_projection_exact=True,
        current_cache_drops_flow='aggressor_flow' not in _bounded_row(row),
        native_sha256=pin,live_adapter_sha256=hashlib.sha256(Path(legacy.__file__).read_bytes()).hexdigest(),
        fixture_evidence=flow_evidence([row],symbol='AAAUSDT',as_of_ms=300150,max_close_delay_ms=1000),
        runtime_authority='NONE',live_ingestion_changed=False,economic_validation=False,
        exchange_requests=0,financial_writes=0)
    if len(sys.argv)!=2:raise ValueError('explicit_new_proof_path_required')
    with Path(sys.argv[1]).open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='fixture_evidence'}))


if __name__=='__main__':main()
