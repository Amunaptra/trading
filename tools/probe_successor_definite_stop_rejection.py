"""Disposable SQLite reproduction; no gateway, network, or canonical state IO."""
import json
from execution_layer_v4.tests.test_successor_stop_moves_v2 import StopMoveTests
from execution_layer_v4.src import successor_stop_moves_v2 as moves


def main():
    fixture=StopMoveTests()
    try:
        ledger,identity,meta,pos,request,row,client,observed=fixture.case()
        before=ledger.active()[0]['verified_protection']
        client.submit_algo_order.side_effect=None
        client.submit_algo_order.return_value=dict(ok=False,http_status=400,error=dict(code=-2021))
        client.signed_get.side_effect=None
        client.signed_get.return_value=dict(ok=False,http_status=400,error=dict(code=-2013))
        error=None
        verification=None
        try:verification=moves.submit_once(client,ledger,**identity,request=request,position=pos)[2]
        except ValueError as exc:error=str(exc)
        after=ledger.active()[0]
        result=dict(test_kind='DISPOSABLE_SQLITE_FAKE_EXCHANGE_REJECTION',exchange_calls=0,exchange_writes=0,
            rejection_code=-2021,lookup_code=-2013,error=error,
            pending_state=(after.get('pending_stop_move') or {}).get('state'),
            original_protection_preserved=after['verified_protection']==before,
            submit_calls=client.submit_algo_order.call_count,
            verification=verification, durable_rejection=(after.get('last_stop_move') or {}).get('state')=='REJECTED',
            defect_reproduced=bool(error and after.get('pending_stop_move')))
        print(json.dumps(result))
        if result['defect_reproduced'] or not result['durable_rejection'] or not result['original_protection_preserved']:
            raise SystemExit(1)
    finally:fixture.doCleanups()


if __name__=='__main__':main()
