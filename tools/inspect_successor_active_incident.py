"""Bounded read-only Demo fill/position/trade evidence for active reservations."""
import json
from pathlib import Path
import sqlite3
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data
from execution_layer_v4.src.successor_v4_intent_v2 import build_verified_fill_intent

ROOT=Path('/srv/ai-server/trading')

def main():
    with sqlite3.connect('file:'+str(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True) as db:
        rows=db.execute("SELECT state,payload FROM reservations WHERE state IN ('SUBMITTING','OUTCOME_UNKNOWN','FILLED')").fetchall()
    gateway=DemoGateway(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    result=[]
    for state,raw in rows:
        row=json.loads(raw);symbol=row['symbol'];lookup=gateway.lookup(row['binding']['entry_request'])
        position=gateway.position(symbol);order=lookup.get('order',{})
        trades=data(gateway.client.demo_get('/fapi/v1/userTrades',dict(symbol=symbol,orderId=order['orderId'],limit=1000))) if order else []
        info=data(gateway.client.demo_get('/fapi/v1/exchangeInfo',signed=False))
        rules=next(x for x in info['symbols'] if x['symbol']==symbol)
        verdict=build_verified_fill_intent(signal_plan=row['signal_plan'],binding=row['binding'],order=order,position=position,submitted_at_ms=row['submitted_at_ms'])
        result.append(dict(state=state,candidate=row['candidate_id'],plan=row['signal_plan'],binding=row['binding'],
            submitted_at_ms=row['submitted_at_ms'],order=order,position=position,trades=trades,
            rules={k:rules.get(k) for k in ('pricePrecision','quantityPrecision','filters')},
            algo_orders=data(gateway.client.open_algo_orders(symbol)),
            fill_verdict={k:v for k,v in verdict.items() if k!='intent'},emergency_exit_attempted=row.get('emergency_exit_attempted')))
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
