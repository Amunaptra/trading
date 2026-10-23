"""One NEW STRK stop, existing archived source/path and saved terminal responses."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sys

CID='da39b85d8ef045675f8075763d45f9d09cdc48341b4177fbd059780668d57415'
PACK=Path('data_lake/research/successor_strk_stop_20261018_v1')
STAGE=Path('/tmp/successor_strk_stop_20261018')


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
        owner=a['owners'][0]['owner'];obs=owner['exit_algo_observations'];exits={r['orderId']:r for r in owner['exit_orders']}
        terminal=[]
        assert obs['candidate_id']==CID and obs['entry_order_id']==owner['entry_order']['orderId']
        for item in obs['observations']:
            r=item['response'];actual=r.get('actualOrderId')
            if not actual:continue
            child=exits[int(actual)];assert r['symbol']==child['symbol'] and r['clientAlgoId']==child['clientOrderId']
            assert D(r['actualQty'])==D(child['executedQty']) and r['algoStatus']=='FINISHED'
            trigger=r.get('triggerTime');assert type(trigger)is int and trigger>0
            terminal.append(dict(algo_id=r['algoId'],child_order_id=child['orderId'],trigger_ms=trigger,
                child_time_ms=child['time'],trigger_to_child_time_ms=child['time']-trigger,
                observed_after_trigger_ms=item['received_at_ms']-trigger,
                fill_vs_trigger_cash=(str((D(r['triggerPrice'])-D(child['avgPrice']))*D(child['executedQty']))),
                exchange_trigger_time_utc=datetime.fromtimestamp(trigger/1000,timezone.utc).isoformat()))
        assert len(terminal)==1 and not owner.get('exit_algo_observation_error')
        result=dict(capture_sha256=pin,cash=cash(a,expected_count=1),source=source(a,s,expected_count=1,input_pin=pin),
            public_path=price(a,s,p,expected_count=1,input_pin=pin),terminal_algo=terminal,
            natural_retention_verified=True,full_response_projection_correction_not_deployed=True,
            extra_exchange_requests=0,runtime_changes=0,economic_cure_established=False)
        with (PACK/'analysis_v1.json').open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
        print(json.dumps(result,indent=2));return
    path=Path('data_lake/research/successor_exit_observations_20261018_v1/heartbeat_after_full_response_tests_v1.json')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='ae1a541f3eced3ccaee772d4f5689417d21a140978c891c59398691e5f00c259':raise ValueError('capture_pin')
    a=json.loads(raw);rows=[r for r in a['owners'] if r['candidate']==CID]
    assert len(rows)==1 and rows[0]['state']=='CLOSED'
    PACK.mkdir(exist_ok=False)
    with (PACK/'capture.json').open('x') as stream:json.dump(dict(a,owners=rows),stream,sort_keys=True,indent=2)


if __name__=='__main__':main()
