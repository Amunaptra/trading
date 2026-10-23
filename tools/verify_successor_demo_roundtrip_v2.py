"""RO exact identity/flatness proof after the controlled Demo test."""
import json
from pathlib import Path
import sqlite3
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data,milliseconds


def main():
    root=Path('/srv/ai-server/trading'); proof_path=root/'research_lab/reports/successor_demo_roundtrip_v2_live.json'
    proof=json.loads(proof_path.read_text()); gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    symbol=proof['plan']['symbol']; position=gateway.position(symbol)
    algos=data(gateway.client.open_algo_orders(symbol)); regular=data(gateway.client.open_orders(symbol))
    if isinstance(algos,dict):algos=algos.get('orders',[])
    ids={leg['algoId'] for leg in proof['verified_protection']}
    remaining=[r['algoId'] for r in algos if r['algoId'] in ids]
    with sqlite3.connect(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3') as db:
        state,payload=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(proof['plan']['candidate_id'],)).fetchone()
    row=json.loads(payload)
    proof.update(post_test_verified_at_ms=milliseconds(),post_test_position_amount=position['positionAmt'],
        remaining_test_algo_ids=remaining,regular_order_count=len(regular),reservation_state=state,
        submit_latency_from_close_ms=row['submitted_at_ms']-proof['plan']['close_time'],
        submit_latency_from_prepared_ms=row['submitted_at_ms']-proof['plan']['prepared_at_ms'],
        actual_notional_usdt=str(float(row['intent']['quantity'])*float(row['intent']['entry_price'])),
        selected_leverage=row['leverage'],test_cleanup_verified=not remaining)
    proof_path.write_text(json.dumps(proof,indent=2))
    print(json.dumps({k:proof[k] for k in ('status','post_test_position_amount','remaining_test_algo_ids',
        'regular_order_count','reservation_state','submit_latency_from_close_ms','submit_latency_from_prepared_ms',
        'actual_notional_usdt','selected_leverage','test_cleanup_verified')}))


if __name__=='__main__':main()
