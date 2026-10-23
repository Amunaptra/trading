"""Bounded read-only exact engineering owner versus published DB read model."""
from contextlib import closing
import json,sqlite3
from pathlib import Path
root=Path('/srv/ai-server/trading')
receipt=json.loads((root/'research_lab/reports/successor_parallel_demo_20261009T143551Z.json').read_text())
model_path=root/'research_lab/reports/v4_closed_trades_db_read_model.json'
with model_path.open('rb') as stream:raw=stream.read(8388609)
if len(raw)>8388608:raise ValueError('read_model_bound')
model=json.loads(raw);result=[]
with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
    for plan in receipt['plans']:
        if plan['symbol']!='ETHUSDT':continue
        row=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(plan['candidate_id'],)).fetchone()
        if not row:raise ValueError('owner_missing')
        owner=json.loads(row[1]);entry=owner.get('entry_order') or {}
        matches=[r for r in model['closed_trades'] if r.get('symbol')=='ETHUSDT'][:5]
        result.append(dict(state=row[0],candidate=plan['candidate_id'],plan_hash=plan['plan_hash'],entry_order_id=entry.get('orderId'),
            exit_orders=[{k:o.get(k) for k in ('orderId','clientOrderId','status','executedQty','updateTime')} for o in owner.get('exit_orders',[])],
            exit_order={k:(owner.get('exit_order') or {}).get(k) for k in ('orderId','clientOrderId','status','executedQty','updateTime')},
            intent_present=bool(owner.get('intent')),exit_progress=owner.get('exit_progress'),closure_keys=[k for k in owner if 'clos' in k],
            model_matches=[{k:r.get(k) for k in ('symbol','plan_hash','entry_order_id','exit_order_id','closed_at','evaluation_reason')} for r in matches]))
print(json.dumps(dict(rows=result,db_parity=model.get('parity'),exchange_requests=0,financial_writes=0)))
