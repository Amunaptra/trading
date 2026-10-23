"""GET-only Demo child auditor; stdin launched inside the existing V4 container."""
from datetime import datetime,timezone
from decimal import Decimal as D
import json
from pathlib import Path
import sqlite3
from contextlib import closing


def reconcile(row,owner,orders,fills,algo,state):
    errors=[];symbol=row['symbol'];side=row['side'];entry=owner['entry_order']
    exits=owner['exit_progress']['exit_orders'];expected=[entry,*exits]
    if state!='CLOSED':errors.append('ledger_not_closed')
    if owner['exit_progress'].get('closure_ready') is not True:errors.append('not_closure_ready')
    if len(orders)!=len(expected) or len(fills)!=len(expected):raise ValueError('order_set')
    all_fills=[]
    for saved,current,fs in zip(expected,orders,fills):
        if not isinstance(current,dict) or not isinstance(fs,list) or len(fs)>=1000:
            errors.append('read_unavailable');continue
        if any(current.get(k)!=saved.get(k) for k in ('orderId','clientOrderId','symbol','side')):
            errors.append('owned_identity')
        if current.get('status')!='FILLED':errors.append('not_filled')
        if D(current['executedQty'])!=D(saved['executedQty']):errors.append('saved_quantity')
        if D(current['avgPrice'])!=D(saved['avgPrice']):errors.append('stored_avg_price')
        if len({f.get('id') for f in fs})!=len(fs):errors.append('duplicate_fill')
        if any(f.get('orderId')!=current['orderId'] or f.get('symbol')!=symbol
               or f.get('side')!=current['side'] or f.get('commissionAsset')!='USDT' for f in fs):
            errors.append('fill_identity_or_fee_asset')
        if sum((D(f['qty']) for f in fs),D(0))!=D(current['executedQty']):errors.append('fill_quantity')
        all_fills.extend(fs)
    eq=D(entry['executedQty']);exitqty=sum((D(o['executedQty']) for o in exits),D(0))
    if exitqty!=eq:errors.append('exit_conservation')
    if any(o.get('reduceOnly') not in (True,'true') or o.get('side')!=('SELL' if side=='long' else 'BUY') for o in exits):
        errors.append('exit_direction_or_reduce_only')
    gross=sum((D(f['realizedPnl']) for f in all_fills),D(0))
    fee=sum((D(f['commission']) for f in all_fills),D(0))
    if gross!=D(row['realized_pnl_usdt']):errors.append('canonical_gross')
    if fee!=D(row['commission_usdt']):errors.append('canonical_fee')
    if gross-fee!=D(row['net_pnl_usdt']):errors.append('canonical_net')
    if not isinstance(algo,dict):errors.append('algo_read_unavailable')
    else:
        if (str(algo.get('actualOrderId'))!=str(exits[0]['orderId'])
                or algo.get('clientAlgoId')!=exits[0]['clientOrderId'] or algo.get('symbol')!=symbol
                or algo.get('orderType')!='STOP_MARKET' or algo.get('workingType')!='MARK_PRICE'
                or algo.get('reduceOnly') not in (True,'true')):errors.append('algo_child_identity')
        if D(str(algo.get('quantity',0)))!=eq:errors.append('algo_quantity')
        original_algos=[a for a in owner['protection_history'] if a.get('clientAlgoId')==exits[0]['clientOrderId']]
        if len(original_algos)!=1 or D(str(algo.get('triggerPrice',0)))!=D(str(original_algos[0]['triggerPrice'])):
            errors.append('submitted_stop_trigger')
    sig=owner['intent']['successor_signal_plan'];sign=D(1 if side=='long' else -1)
    reference=D(str(sig['entry_reference']));stop=D(str(owner['original_stop_price']));actual=D(entry['avgPrice'])
    plannedrisk=abs(reference-stop);risk=abs(actual-stop)*eq
    exitmean=sum((D(o['avgPrice'])*D(o['executedQty']) for o in exits),D(0))/eq
    return dict(symbol=symbol,side=side,candidate=row['successor_candidate_id'],
        opened_at=row['opened_at'],closed_at=row['closed_at'],passed=not errors,errors=errors,
        ledger_state=state,payload_status_is_legacy_metadata=owner.get('status'),
        actual_entry=str(actual),source_entry=str(reference),initial_stop=str(stop),actual_exit=str(exitmean),
        quantity=str(eq),initial_cash_risk=str(risk),gross=str(gross),commission=str(fee),net=str(gross-fee),
        entry_adverse_slippage_r=str(sign*(actual-reference)/plannedrisk),
        exit_adverse_slippage_r=str(sign*(stop-exitmean)/(risk/eq)),
        stop_algo_child_verified='algo_child_identity' not in errors and 'algo_read_unavailable' not in errors,
        submitted_stop_trigger=algo.get('triggerPrice') if isinstance(algo,dict) else None,
        normalized_stop_price_not_equal_to_raw_plan=D(str(algo.get('triggerPrice',0)))!=stop
            if isinstance(algo,dict) else None,
        initial_stop_create_ms=algo.get('createTime') if isinstance(algo,dict) else None,
        entry_fill_to_stop_create_ms=int(algo['createTime'])-int(entry['updateTime'])
            if isinstance(algo,dict) and algo.get('createTime') else None,
        opened_to_exit_seconds=(datetime.fromisoformat(row['closed_at'])-datetime.fromisoformat(row['opened_at'])).total_seconds(),
        current_exchange_inventory_verified=False,funding_settlement_verified=False)


def main(snapshot):
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
    root=Path('/srv/ai-server/trading');selected=[r for r in snapshot['new_rows'] if r['outcome']=='stop']
    if len(selected)!=2 or {r['symbol'] for r in selected}!={'SUSDT','APTUSDT'}:raise ValueError('fixed_two_stops')
    client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_bytes()))
    original=client._request;calls=[]
    def read_only(method,base,path,*args,**kwargs):
        if method!='GET' or base!=DEMO:raise ValueError('get_only_demo')
        if len(calls)>=10:raise ValueError('request_bound')
        calls.append(path);return original(method,base,path,*args,**kwargs)
    client._request=read_only
    def get(path,params):
        r=client.demo_get(path,params)
        if r.get('http_status') in (418,429):raise ValueError('rate_limit_stop_no_retry')
        return r.get('data') if r.get('ok') is True else None
    rows=[]
    with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        for row in selected:
            owner=snapshot['new_owners'][row['successor_candidate_id']]
            state=db.execute('SELECT state FROM reservations WHERE candidate=?',(row['successor_candidate_id'],)).fetchone()
            if not state:raise ValueError('state_missing')
            saved=[owner['entry_order'],*owner['exit_progress']['exit_orders']]
            if len(saved)!=2:raise ValueError('exact_single_exit_case_required')
            orders=[];fills=[]
            for s in saved:
                orders.append(get('/fapi/v1/order',dict(symbol=row['symbol'],orderId=s['orderId'])))
                fills.append(get('/fapi/v1/userTrades',dict(symbol=row['symbol'],orderId=s['orderId'],limit=1000)))
            algos=[a for a in owner['protection_history'] if a.get('clientAlgoId')==saved[-1]['clientOrderId']]
            if len(algos)!=1:raise ValueError('exact_owned_algo_required')
            algo=get('/fapi/v1/algoOrder',dict(algoId=algos[0]['algoId']))
            result=reconcile(row,owner,orders,fills,algo,state[0])
            result['read_evidence']=dict(orders=orders,fills=fills,algo=algo,ledger_state=state[0])
            rows.append(result)
    print(json.dumps(dict(captured_at=datetime.now(timezone.utc).isoformat(),rows=rows,signed_demo_gets=len(calls),
        exchange_writes=0,runtime_writes=0,passed=all(r['passed'] for r in rows),
        role='EXACT_TWO_STOPS_ORDER_FILL_AND_ALGO_CHILD_AUDIT_NOT_PRICE_PATH_CAUSATION'),sort_keys=True,indent=2))
