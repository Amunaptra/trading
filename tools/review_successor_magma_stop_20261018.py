"""One NEW closed owner only; fixed input, bounded existing archive, no API."""
import argparse,hashlib,json,sys
from pathlib import Path
from decimal import Decimal as D

CID='918a374eb39d6e22a71133042a7ade2136b9c08151635c74690b8db7904010db'
PIN='d2392cf44249b8c968041a6dc1e2799e146b624576e5ad03d8d0da490466f98a'
PACK=Path('data_lake/research/successor_magma_stop_20261018_v1')
STAGE=Path('/tmp/successor_magma_stop_20261018')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--capture',action='store_true');parser.add_argument('--analyze',action='store_true');a=parser.parse_args()
    if a.capture:
        sys.path.insert(0,str(STAGE))
        import capture_successor_post_clock_sources_20261017 as source
        import capture_successor_post_clock_public_paths_20261017 as forward
        path=STAGE/'capture.json';pin=hashlib.sha256(path.read_bytes()).hexdigest()
        source.main(capture_path=path,input_pin=pin,expected_count=1,stage=STAGE)
        forward.main(capture_path=path,input_pin=pin,stage=STAGE,archive_day='2026-10-18')
        return
    if a.analyze:
        from tools.analyze_successor_post_clock_epoch_20261017 import analyze as cash
        from tools.analyze_successor_post_clock_sources_20261017 import analyze as source
        from tools.analyze_successor_post_clock_public_paths_20261017 import analyze as path
        from tools.decompose_retained_terminal_cash_20261018 import analyze as terminal
        raw=(PACK/'capture.json').read_bytes();capture=json.loads(raw);pin=hashlib.sha256(raw).hexdigest()
        if len(capture['owners'])!=1 or capture['owners'][0]['candidate']!=CID:raise ValueError('exact_new_owner')
        src=json.loads((PACK/'original_sources_v1.json').read_bytes());prices=json.loads((PACK/'public_paths_v1.json').read_bytes())
        result=dict(input_sha256=pin,whole_capture_sha256=PIN,
            cash=cash(capture,expected_count=1),source=source(capture,src,expected_count=1,input_pin=pin),
            public_path=path(capture,src,prices,expected_count=1,input_pin=pin),terminal_cash=terminal(capture),
            new_closed_owner_selection_not_outcome_selection=True,economic_cure_established=False,
            exchange_requests=0,runtime_changes=0,threshold_changes=0)
        o=capture['owners'][0]['owner'];child=o['exit_orders'][0]
        observation=next(r for r in o['exit_algo_observations']['observations'] if r['response'].get('actualOrderId'))
        reply=observation['response']
        if reply['actualType']!='MARKET' or reply['orderType']!='STOP_MARKET':raise ValueError('actual_exit_type')
        result['timing']=dict(entry_ms=o['entry_order']['time'],exit_ms=child['time'],trigger_ms=reply['triggerTime'],
            trigger_to_child_ms=child['time']-reply['triggerTime'],
            local_read_after_trigger_ms=observation['received_at_ms']-reply['triggerTime'],
            holding_ms=child['time']-o['entry_order']['time'],
            exit_fill_minus_trigger_cash=str((D(reply['triggerPrice'])-D(child['avgPrice']))*D(child['executedQty'])))
        with (PACK/'analysis_v1.json').open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
        print(json.dumps(result,indent=2));return
    current=Path('data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1852_v1.json')
    raw=current.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError('frozen_capture_pin')
    capture=json.loads(raw);old=json.loads(Path('data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1837_v1.json').read_bytes())
    old_closed={r['candidate'] for r in old['owners'] if r['state']=='CLOSED'}
    rows=[r for r in capture['owners'] if r['state']=='CLOSED' and r['candidate'] not in old_closed]
    if len(rows)!=1 or rows[0]['candidate']!=CID:raise ValueError('all_new_closed_not_stop_filter')
    PACK.mkdir(exist_ok=False)
    with (PACK/'capture.json').open('x') as stream:json.dump(dict(capture,owners=rows),stream,sort_keys=True,indent=2)


if __name__=='__main__':main()
