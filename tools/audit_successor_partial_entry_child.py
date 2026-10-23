"""Single LUMIA partial entry:5bounded signed DemoGETs, no writes."""
from datetime import datetime,timezone
from decimal import Decimal as D
import json
from pathlib import Path


def main(row,owner):
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
    if row['symbol']!='LUMIAUSDT' or row['successor_candidate_id']!='e083d65c78faccd5ab425d9fc8e7cd29a12f213e000c782630f61cd7df1d3297':raise ValueError('exact_case')
    client=DemoTransport(json.loads((Path('/srv/ai-server/trading')/'execution_layer_v4/config/settings.json').read_bytes()))
    original=client._request;calls=[]
    def guard(method,base,path,*args,**kwargs):
        if method!='GET' or base!=DEMO or path not in ('/fapi/v1/order','/fapi/v1/userTrades','/fapi/v1/algoOrder') or len(calls)>=5:
            raise ValueError('five_demo_get_only')
        calls.append(path);return original(method,base,path,*args,**kwargs)
    client._request=guard
    def get(path,params):
        response=client.demo_get(path,params)
        if response.get('http_status') in (418,429):raise ValueError('rate_limit_no_retry')
        if not response.get('ok'):raise ValueError('read_unavailable')
        return response['data']
    exits=owner['exit_progress']['exit_orders']
    if len(exits)!=1:raise ValueError('single_exit')
    saved=[owner['entry_order'],exits[0]];orders=[];fills=[]
    for e in saved:
        orders.append(get('/fapi/v1/order',dict(symbol=row['symbol'],orderId=e['orderId'])))
        fills.append(get('/fapi/v1/userTrades',dict(symbol=row['symbol'],orderId=e['orderId'],limit=1000)))
    algo=get('/fapi/v1/algoOrder',dict(clientAlgoId=exits[0]['clientOrderId']))
    errors=[]
    for i,(order,fs,e) in enumerate(zip(orders,fills,saved)):
        if (order['orderId']!=e['orderId'] or order['clientOrderId']!=e['clientOrderId'] or order['symbol']!=row['symbol']):errors.append('order_identity')
        if order['status'] not in (('FILLED','EXPIRED','CANCELED') if i==0 else ('FILLED',)):errors.append('nonterminal_order')
        if not isinstance(fs,list) or not 0<len(fs)<1000 or len({f['id'] for f in fs})!=len(fs):raise ValueError('fill_bound')
        if any(f['orderId']!=order['orderId'] or f['symbol']!=row['symbol'] or f['commissionAsset']!='USDT' for f in fs):errors.append('fill_identity')
        if sum((D(f['qty']) for f in fs),D(0))!=D(order['executedQty']):errors.append('fill_qty')
        if sum((D(f['quoteQty']) for f in fs),D(0))!=D(order['cumQuote']):errors.append('fill_quote')
    qty=D(orders[0]['executedQty']);quote=D(orders[0]['cumQuote'])
    if qty!=D(str(row['qty'])) or qty!=D(orders[1]['executedQty']):errors.append('closed_quantity')
    if quote/qty!=D(str(row['entry_price'])):errors.append('canonical_cash_vwap')
    allfills=[*fills[0],*fills[1]];gross=sum((D(f['realizedPnl']) for f in allfills),D(0));fee=sum((D(f['commission']) for f in allfills),D(0))
    if gross!=D(str(row['realized_pnl_usdt'])) or fee!=D(str(row['commission_usdt'])) or gross-fee!=D(str(row['net_pnl_usdt'])):errors.append('canonical_money')
    if str(algo['actualOrderId'])!=str(orders[1]['orderId']) or algo['clientAlgoId']!=orders[1]['clientOrderId'] or D(str(algo['actualQty']))!=qty:
        errors.append('owned_algo_child')
    print(json.dumps(dict(captured_at=datetime.now(timezone.utc).isoformat(),candidate=row['successor_candidate_id'],
        passed=not errors,errors=errors,orders=orders,fills=fills,algo=algo,entry_executed_cash_vwap=str(quote/qty),
        partial_fill=D(orders[0]['origQty'])>qty,canonical_net=str(gross-fee),signed_demo_gets=len(calls),exchange_writes=0,runtime_writes=0)))
