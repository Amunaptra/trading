"""One explicit real read pair; not a natural entry or order/fill proof."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from .entry_market_capture_v2 import ReadOnlyMarketCapture, MarketReadFailure
from .public_5m_feed_v2 import _identity
from .run_structure_sweep import _atomic_json

def validate_output(root, target):
    root=Path(root).resolve();target=Path(target).resolve()
    if target.parent!=(root/'research_lab/runtime/entry_v2_pilot').resolve() or not target.name.startswith('cpc_successor_market_transport_probe_v2_'):
        raise ValueError('probe_output_scope_invalid')
    if target.exists():raise ValueError('probe_output_already_exists')
    if not target.parent.is_dir():raise ValueError('probe_output_parent_missing')
    return target

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True)
    p.add_argument('--symbol',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    root=a.root.resolve();target=validate_output(root,a.output);_identity(a.symbol)
    report=dict(schema_version='CPCSuccessorMarketTransportProbeV2',symbol=a.symbol,
        cohort='MANUAL_READ_PAIR_NOT_NATURAL_ENTRY_NOT_FORWARD_OUTCOME',runtime_authority='NONE',
        execution_authority='NONE',eligible_for_execution=False,economic_validation=False,
        exchange_writes=0,started_at_ms=time.time_ns()//1000000)
    try:
        capture=ReadOnlyMarketCapture.from_root(root);market=capture(a.symbol)
        assert market['commission']['execution_environment']=='binance_futures_demo'
        assert float(market['quote']['best_bid'])>0 and float(market['quote']['best_ask'])>=float(market['quote']['best_bid'])
        assert float(market['commission']['taker_rate'])>=0
        report.update(status='READ_PAIR_VERIFIED',market=market)
    except Exception as exc:
        report.update(status='UNAVAILABLE',error_code=str(exc) if isinstance(exc,MarketReadFailure) else type(exc).__name__,
            request_counts=getattr(exc,'request_counts',{}),market_read_failures=getattr(exc,'details',[]))
    report['completed_at_ms']=time.time_ns()//1000000
    report['source_hashes']={name:hashlib.sha256((root/'research_lab/cpc_successor_v1'/name).read_bytes()).hexdigest()
        for name in ('entry_market_capture_v2.py','entry_market_scheduler_v2.py','entry_market_join_v2.py')}
    _atomic_json(target,report)
    print(json.dumps({k:report.get(k) for k in ('status','symbol','error_code','exchange_writes')}))
    return 0 if report['status']=='READ_PAIR_VERIFIED' else 1
if __name__=='__main__':raise SystemExit(main())
