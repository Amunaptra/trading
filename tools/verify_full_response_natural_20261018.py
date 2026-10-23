"""Exact two new natural PL closes; saved responses only, no exchange IO."""
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

PACK=Path('data_lake/research/successor_exit_full_response_20261018_v1')
CANDIDATES={
    'd876603d7c9d12a8c33f59763e3e6059d70c2f1c56519b7cedbaecba4dd6dc29',
    'a88358788b5cc62c1be65a6d7cc2031fcc4f82d7280112a8c01e25f10a1202cb'}


def main():
    path=PACK/'heartbeat_20261018T1258_v1.json';raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='96b97e0cd019eb1065d4ec5573687f61d5e142a41318441a0b275bab47aceff8':raise ValueError('capture_pin')
    capture=json.loads(raw);rows=[]
    for row in capture['owners']:
        if row['candidate'] not in CANDIDATES:continue
        owner=row['owner'];canonical=row['canonical'];evidence=owner['exit_algo_observations']
        assert row['state']=='CLOSED' and canonical['outcome']=='profit_lock'
        assert evidence['candidate_id']==row['candidate'] and evidence['entry_order_id']==owner['entry_order']['orderId']
        assert not owner.get('exit_algo_observation_error')
        registry={r['algoId']:r for r in owner['protection_history']+owner['verified_protection']}
        children={r['orderId']:r for r in owner['exit_orders']};terminal=[]
        for item in evidence['observations']:
            algo=item['response'];saved=registry[algo['algoId']]
            assert algo['symbol']==owner['symbol'] and algo['clientAlgoId']==saved['clientAlgoId']
            assert algo['workingType']=='MARK_PRICE'
            if not algo.get('actualOrderId'):
                assert algo['triggerTime']==0;continue
            child=children[int(algo['actualOrderId'])]
            assert algo['algoStatus']=='FINISHED' and algo['actualType']=='MARKET'
            assert D(algo['actualPrice'])==D(child['avgPrice'])
            assert D(algo['actualQty'])==D(child['executedQty'])
            assert child['symbol']==owner['symbol'] and child['clientOrderId']==algo['clientAlgoId']
            assert child['reduceOnly'] is True and child['status']=='FILLED'
            assert child['side']==('SELL' if owner['side']=='long' else 'BUY')
            sign=D(1) if owner['side']=='long' else D(-1)
            cash=sign*(D(child['avgPrice'])-D(algo['triggerPrice']))*D(child['executedQty'])
            assert 0<algo['triggerTime']<=child['time']<=item['received_at_ms']
            terminal.append(dict(algo_id=algo['algoId'],child_order_id=child['orderId'],
                actual_price=algo['actualPrice'],trigger_price=algo['triggerPrice'],actual_qty=algo['actualQty'],
                trigger_ms=algo['triggerTime'],child_time_ms=child['time'],
                trigger_to_child_time_ms=child['time']-algo['triggerTime'],
                read_after_trigger_ms=item['received_at_ms']-algo['triggerTime'],
                fill_minus_trigger_directional_cash=str(cash),full_actual_fields_verified=True))
        assert len(terminal)==1 and owner['exit_progress']['closure_ready'] is True
        assert D(canonical['realized_pnl_usdt'])-D(canonical['commission_usdt'])==D(canonical['net_pnl_usdt'])
        rows.append(dict(candidate=row['candidate'],symbol=owner['symbol'],side=owner['side'],
            outcome=canonical['outcome'],net_excluding_funding=canonical['net_pnl_usdt'],
            execution_incident=owner.get('execution_incident'),evaluation_eligible=canonical['evaluation_eligible'],
            natural_full_response_fields_verified=True,terminal=terminal))
    assert len(rows)==2
    proof=dict(capture_sha256=hashlib.sha256(raw).hexdigest(),rows=rows,
        net_excluding_funding=str(sum(D(r['net_excluding_funding']) for r in rows)),
        actual_process_pid=1264621,process_epoch_ms=capture['consumer_process_epoch_ms'],
        all_two_winners_retained=True,unknown_trigger_times_not_fabricated=True,
        zero_claim_of_full_tick_path_or_unique_economic_cause=True,
        new_source_archive_replay=False,exchange_requests=0,runtime_changes=0,economic_cure_established=False)
    with (PACK/'natural_full_response_proof_v1.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof,indent=2))


if __name__=='__main__':main()
