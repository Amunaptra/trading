"""Exact NEW ZEREBRO stop, bounded existing archive replay and saved terminal evidence."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sys

CID='d3eba34448b24313043fb37c29e30957e4d28cf3e4c9190ea31e6bd7f9d51c03'
PACK=Path('data_lake/research/successor_zerebro_stop_20261018_v1')
STAGE=Path('/tmp/successor_zerebro_stop_20261018')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--capture',action='store_true');parser.add_argument('--analyze',action='store_true');args=parser.parse_args()
    if args.capture:
        sys.path.insert(0,str(STAGE))
        import capture_successor_post_clock_sources_20261017 as original
        import capture_successor_post_clock_public_paths_20261017 as forward
        path=STAGE/'capture.json';pin=hashlib.sha256(path.read_bytes()).hexdigest()
        original.main(capture_path=path,input_pin=pin,expected_count=1,stage=STAGE)
        forward.main(capture_path=path,input_pin=pin,stage=STAGE,archive_day='2026-10-18')
        return
    if args.analyze:
        from tools.analyze_successor_post_clock_epoch_20261017 import analyze as cash
        from tools.analyze_successor_post_clock_sources_20261017 import analyze as source
        from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as price
        raw=(PACK/'capture.json').read_bytes();a=json.loads(raw);pin=hashlib.sha256(raw).hexdigest()
        s=json.loads((PACK/'original_sources_v1.json').read_bytes());p=json.loads((PACK/'public_paths_v1.json').read_bytes())
        owner=a['owners'][0]['owner'];obs=owner['exit_algo_observations'];exits={int(r['orderId']):r for r in owner['exit_orders']}
        registry={r['algoId']:r for r in owner['protection_history']+owner['verified_protection']}
        terminal=[]
        assert obs['candidate_id']==CID and obs['entry_order_id']==owner['entry_order']['orderId']
        for item in obs['observations']:
            r=item['response'];actual=r.get('actualOrderId')
            saved=registry[r['algoId']]
            assert r['symbol']==owner['symbol'] and r['clientAlgoId']==saved['clientAlgoId']
            if not actual:continue
            child=exits[int(actual)]
            assert child['reduceOnly'] is True and child['status']=='FILLED' and child['side']=='SELL'
            assert r['symbol']==child['symbol'] and r['clientAlgoId']==child['clientOrderId']
            assert D(r['actualQty'])==D(child['executedQty']) and D(r['actualPrice'])==D(child['avgPrice'])
            assert r['algoStatus']=='FINISHED' and r['actualType']=='MARKET' and r['workingType']=='MARK_PRICE'
            trigger=r['triggerTime'];assert 0<trigger<=child['time']<=item['received_at_ms']
            terminal.append(dict(algo_id=r['algoId'],child_order_id=child['orderId'],trigger_ms=trigger,
                child_time_ms=child['time'],trigger_to_child_time_ms=child['time']-trigger,
                observed_after_trigger_ms=item['received_at_ms']-trigger,
                actual_price=r['actualPrice'],trigger_price=r['triggerPrice'],actual_qty=r['actualQty'],
                fill_vs_trigger_cash=str((D(child['avgPrice'])-D(r['triggerPrice']))*D(child['executedQty'])),
                exchange_trigger_time_utc=datetime.fromtimestamp(trigger/1000,timezone.utc).isoformat()))
        assert len(terminal)==1 and not owner.get('exit_algo_observation_error')
        result=dict(capture_sha256=pin,cash=cash(a,expected_count=1),source=source(a,s,expected_count=1,input_pin=pin),
            public_path=price(a,s,p,expected_count=1,input_pin=pin),terminal_algo=terminal,
            natural_full_response_verified=True,extra_exchange_requests=0,runtime_changes=0,economic_cure_established=False)
        with (PACK/'analysis_v1.json').open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
        print(json.dumps(result,indent=2));return
    path=Path('data_lake/research/successor_exit_full_response_20261018_v1/heartbeat_20261018T1600_v1.json')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='ce62551bb56c38325f58da2019cdcf59eda7a9f666feedbdca9334c86cd7aa87':raise ValueError('capture_pin')
    a=json.loads(raw);rows=[r for r in a['owners'] if r['candidate']==CID]
    assert len(rows)==1 and rows[0]['state']=='CLOSED'
    PACK.mkdir(exist_ok=False)
    with (PACK/'capture.json').open('x') as stream:json.dump(dict(a,owners=rows),stream,sort_keys=True,indent=2)

if __name__=='__main__':main()
