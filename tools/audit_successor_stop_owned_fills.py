"""Cold exact-ID Demo GET audit; never submits/cancels or changes runtime."""
import json,sqlite3
from pathlib import Path
from contextlib import closing
from datetime import datetime,timezone
from decimal import Decimal as D
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
root=Path('/srv/ai-server/trading')
inventory=json.loads((root/'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json').read_text())
rows=[r for r in inventory['rows'] if r['symbol'] in ('USUSDT','KAIAUSDT','PHAUSDT','STRKUSDT','METUSDT','WUSDT')
      and str(r['opened_at']).startswith('2026-10-09')][:12]
client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
original=client._request;calls=[]
def get_only(method,base,path,*args,**kwargs):
    if method!='GET' or base!=DEMO:raise ValueError('get_only_demo_required')
    calls.append(path);return original(method,base,path,*args,**kwargs)
client._request=get_only
def get(path,params):
    answer=client.demo_get(path,params)
    if answer.get('ok') is not True:return None
    return answer.get('data')
owners=[]
with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
    for r in rows:
        entry=db.execute('SELECT state,plan_hash,payload FROM reservations WHERE candidate=?',(r['successor_candidate_id'],)).fetchone()
        if not entry or entry[0]!='CLOSED' or entry[1]!=r['plan_hash']:raise ValueError('owner_identity')
        owners.append(json.loads(entry[2]))
results=[]
for row,owner in zip(rows,owners):
    entry=owner['entry_order'];exits=owner.get('exit_orders') or ([owner['exit_order']] if owner.get('exit_order') else [])
    if not 1<=len(exits)<=10:raise ValueError('exit_set_bound')
    seen=set();errors=[];matched=[];orders=[]
    for saved in [entry]+exits:
        oid=saved['orderId']
        if oid in seen:errors.append('duplicate_owned_order');continue
        seen.add(oid)
        current=get('/fapi/v1/order',dict(symbol=row['symbol'],orderId=oid))
        fills=get('/fapi/v1/userTrades',dict(symbol=row['symbol'],orderId=oid,limit=1000))
        if not isinstance(current,dict) or not isinstance(fills,list) or len(fills)>=1000:
            errors.append('exact_read_unavailable');continue
        if (current.get('symbol')!=row['symbol'] or current.get('orderId')!=oid
                or current.get('side')!=saved['side'] or current.get('status')!='FILLED'
                or current.get('clientOrderId')!=saved.get('clientOrderId')):errors.append('order_mismatch')
        exact=[f for f in fills if f.get('orderId')==oid and f.get('symbol')==row['symbol'] and f.get('side')==saved['side']]
        if len(exact)!=len(fills) or len({f.get('id') for f in exact})!=len(exact):errors.append('fill_identity')
        if sum((D(f['qty']) for f in exact),D(0))!=D(current['executedQty']):errors.append('fill_quantity')
        if any(f.get('commissionAsset')!='USDT' for f in exact):errors.append('non_usdt_fee')
        matched.extend(exact)
        orders.append({k:current.get(k) for k in ('orderId','clientOrderId','side','type','status','executedQty','avgPrice','reduceOnly','updateTime')})
    gross=sum((D(f['realizedPnl']) for f in matched),D(0));fee=sum((D(f['commission']) for f in matched),D(0))
    if gross!=D(row['realized_pnl_usdt']):errors.append('canonical_gross_mismatch')
    if fee!=D(row['commission_usdt']):errors.append('canonical_fee_mismatch')
    if gross-fee!=D(row['net_pnl_usdt']):errors.append('canonical_net_mismatch')
    signal=owner['signal_plan'];sign=D(1 if row['side']=='long' else -1)
    reference=D(signal['entry_reference']);stop=D(signal['stop_price']);actual=D(entry['avgPrice'])
    plannedrisk=abs(reference-stop)
    result=dict(symbol=row['symbol'],side=row['side'],outcome=row['outcome'],candidate=row['successor_candidate_id'],opened_at=row['opened_at'],closed_at=row['closed_at'],
        actual_gross=str(gross),actual_fee=str(fee),actual_net_excluding_funding=str(gross-fee),
        entry_slippage_r=str(sign*(actual-reference)/plannedrisk) if plannedrisk else None,
        order_rows=orders,errors=errors,passed=not errors,owned_exit_quantity=str(sum((D(o['executedQty']) for o in exits),D(0))),
        entry_quantity=entry['executedQty'],original_stop=signal['stop_price'],target=signal['target_price'],
        stop_move_count=len(owner.get('protection_history') or []))
    results.append(result)
    print(json.dumps(dict(symbol=result['symbol'],outcome=result['outcome'],passed=result['passed'],errors=errors)),flush=True)
report=dict(at_utc=datetime.now(timezone.utc).isoformat(),rows=results,exchange_gets=len(calls),exchange_writes=0,
    runtime_writes=0,passed=all(r['passed'] for r in results),funding_accounting_proven=False)
path=root/'research_lab/reports'/('successor_stop_owned_fills_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
path.write_text(json.dumps(report,indent=2));print(json.dumps(dict(report=str(path),**report)))
