"""Exact, read-only Demo incident evidence; never submits orders."""
import json
from pathlib import Path
import sqlite3
import argparse

from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway, data
from execution_layer_v4.src.successor_v4_intent_v2 import build_verified_fill_intent

ROOT = Path('/srv/ai-server/trading')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--report',action='store_true');args=parser.parse_args()
    with sqlite3.connect('file:'+str(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro', uri=True) as db:
        rows=db.execute('SELECT state,payload FROM reservations WHERE symbol=? ORDER BY expires DESC LIMIT 1', ('VELVETUSDT',)).fetchall()
    state,raw=rows[0]; row=json.loads(raw)
    gateway=DemoGateway(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    lookup=gateway.lookup(row['binding']['entry_request'])
    position=gateway.position('VELVETUSDT')
    algos=data(gateway.client.open_algo_orders('VELVETUSDT'))
    regular=data(gateway.client.open_orders('VELVETUSDT'))
    order=lookup.get('order', {})
    verdict=build_verified_fill_intent(signal_plan=row['signal_plan'],binding=row['binding'],order=order,position=position,submitted_at_ms=row['submitted_at_ms'])
    out=dict(state=state,candidate=row['candidate_id'],emergency_exit_attempted=row.get('emergency_exit_attempted'),
        plan=row['signal_plan'],request=row['binding']['entry_request'],risk=row['binding']['risk_evidence'],
        lookup=lookup,position=position,algos=algos,regular=regular,
        pure_fill_verdict={k:v for k,v in verdict.items() if k!='intent'})
    if order.get('orderId'):
        out['emergency_order']=gateway.lookup(dict(symbol='VELVETUSDT',newClientOrderId='sv2exit_'+str(order['orderId'])))
    if args.report:
        from execution_layer_v4.successor_demo_consumer_v2 import atomic
        atomic(ROOT/'research_lab/reports/successor_velvet_incident_exchange.json',out)
    print(json.dumps(out,indent=2))

if __name__=='__main__': main()
