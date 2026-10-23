"""Bounded Demo GET-only audit of all six previously declared adverse TP envelopes."""
import argparse,hashlib,json,sqlite3
from collections import Counter
from contextlib import closing
from decimal import Decimal as D
from pathlib import Path
from datetime import datetime,timezone

ALGO_FIELDS=('algoId','clientAlgoId','symbol','side','positionSide','orderType','workingType',
    'triggerPrice','quantity','algoStatus','actualOrderId','actualPrice','actualQty',
    'createTime','triggerTime','updateTime')
ORDER_FIELDS=('orderId','clientOrderId','symbol','side','status','type','origType','workingType',
    'reduceOnly','executedQty','avgPrice','time','updateTime')
TRADE_FIELDS=('id','orderId','symbol','side','qty','price','realizedPnl','commission',
    'commissionAsset','time','positionSide')


def verify(expected_algo,expected_exit,algo,order,trades):
    errors=[]
    for key in ('algoId','clientAlgoId','symbol','side','orderType','workingType'):
        if algo.get(key)!=expected_algo.get(key):errors.append('algo_'+key+'_mismatch')
    for key in ('triggerPrice','quantity'):
        if D(str(algo.get(key,'0')))!=D(str(expected_algo[key])):errors.append('algo_'+key+'_mismatch')
    for key in ('orderId','clientOrderId','symbol','side','status','type','reduceOnly'):
        if order.get(key)!=expected_exit.get(key):errors.append('exit_'+key+'_mismatch')
    for key in ('avgPrice','executedQty'):
        if D(str(order.get(key,'0')))!=D(str(expected_exit[key])):errors.append('exit_'+key+'_mismatch')
    linked=algo.get('actualOrderId')
    link_known=linked not in (None,'',0,'0')
    if link_known and str(linked)!=str(order.get('orderId')):errors.append('algo_exit_link_mismatch')
    if not isinstance(trades,list) or len(trades)>=100:raise ValueError('trade_response_bound')
    matched=[t for t in trades if t.get('orderId')==expected_exit['orderId']]
    if len({t['id'] for t in matched})!=len(matched):errors.append('duplicate_trade_id')
    if any(t.get('symbol')!=order.get('symbol') or t.get('side')!=order.get('side') for t in matched):errors.append('trade_owner_mismatch')
    qty=sum((D(t['qty']) for t in matched),D(0))
    if qty!=D(expected_exit['executedQty']):errors.append('full_exit_fills_missing')
    avg=sum((D(t['qty'])*D(t['price']) for t in matched),D(0))/qty if qty>0 else None
    if avg is None or abs(avg-D(expected_exit['avgPrice']))>D('0.00000001'):errors.append('fill_weighted_price_mismatch')
    trigger=algo.get('triggerTime');update=order.get('updateTime')
    delay=update-trigger if type(trigger) is int and trigger>0 and type(update) is int else None
    return dict(passed=not errors,errors=errors,actual_algo_exit_link_proven=link_known and not errors,
        weighted_fill_price=str(avg) if avg is not None else None,matched_fill_count=len(matched),
        trigger_to_order_update_ms=delay,trigger_clock_known=delay is not None)


def main():
    p=argparse.ArgumentParser()
    for n in ('root','basis','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    raw=a.basis.read_bytes();basis=json.loads(raw)
    if basis['source_denominator']!=100:raise ValueError('full_parent_cohort_required')
    selected=[r for r in basis['rows'] if r['outcome']=='tp1' and r['state']=='ADVERSE_OUTSIDE_MARK_ENVELOPE']
    if len(selected)!=6 or len({r['candidate'] for r in selected})!=6:raise ValueError('exact_six_declared_cases_required')
    expected=[]
    with closing(sqlite3.connect((a.root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        for row in selected:
            found=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(row['candidate'],)).fetchall()
            if len(found)!=1 or found[0][0]!='CLOSED':raise ValueError('closed_owner_required')
            owner=json.loads(found[0][1]);plan=owner['signal_plan'];exits=owner['exit_orders']
            if plan['candidate_id']!=row['candidate'] or plan['symbol']!=row['symbol'] or plan['side']!=row['side']:raise ValueError('owner_identity')
            if len(exits)!=1 or not exits[0]['clientOrderId'].startswith('v4tp1_'+row['symbol']+'_'):raise ValueError('single_owned_tp_exit_required')
            cid=exits[0]['clientOrderId'];legs=[x for x in owner['protection_history'] if x.get('clientAlgoId')==cid]
            unique={x['algoId']:x for x in legs}
            if len(unique)!=1:raise ValueError('unique_original_tp_required')
            expected.append((row,list(unique.values())[0],exits[0]))
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
    settings=json.loads((a.root/'execution_layer_v4/config/settings.json').read_bytes())
    client=DemoTransport(settings);original=client._request;calls=[]
    if not client.has_credentials():
        raise ValueError('audit_existing_demo_credentials_required')
    def get_only(method,base,path,*args,**kwargs):
        if method!='GET' or base!=DEMO or path not in ('/fapi/v1/algoOrder','/fapi/v1/order','/fapi/v1/userTrades') or len(calls)>=18:
            raise ValueError('audit_read_only_bound')
        calls.append(path);return original(method,base,path,*args,**kwargs)
    client._request=get_only
    results=[];stopped=False
    for row,leg,exit in expected:
        result=dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'])
        if stopped:results.append(dict(result,state='UNKNOWN_AFTER_RATE_LIMIT'));continue
        data=[]
        for path,params in (('/fapi/v1/algoOrder',{'algoId':leg['algoId']}),
                            ('/fapi/v1/order',{'symbol':row['symbol'],'orderId':exit['orderId']}),
                            ('/fapi/v1/userTrades',{'symbol':row['symbol'],'orderId':exit['orderId'],'limit':100})):
            response=client.demo_get(path,params)
            if not response.get('ok'):
                code=(response.get('error') or {}).get('code');stopped=response.get('http_status') in (418,429)
                result.update(state='UNKNOWN_EXCHANGE_READ',http_status=response.get('http_status'),error_code=code if isinstance(code,int) else 'READ_FAILED')
                break
            data.append(response['data'])
        if len(data)==3:
            algo,order,trades=data;check=verify(leg,exit,algo,order,trades)
            result.update(state='EXACT_DEMO_LINKED_EXIT' if check['passed'] and check['actual_algo_exit_link_proven'] else 'LINK_UNPROVEN' if check['passed'] else 'MISMATCH',
                check=check,algo={k:algo.get(k) for k in ALGO_FIELDS},order={k:order.get(k) for k in ORDER_FIELDS},
                trades=[{k:t.get(k) for k in TRADE_FIELDS} for t in trades if t.get('orderId')==exit['orderId']])
        results.append(result);print(json.dumps(dict(symbol=row['symbol'],state=result['state'])),flush=True)
    session=getattr(client._local,'session',None)
    if session is not None:session.close()
    report=dict(rows=results,observed_at=datetime.now(timezone.utc).isoformat(),basis_sha256=hashlib.sha256(raw).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),signed_demo_gets=len(calls),
        request_counts=dict(Counter(calls)),exchange_writes=0,financial_writes=0,environment='binance_futures_demo',
        historical_exit_contract_quotes_available=False,economic_validation=False)
    with a.output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2,allow_nan=False)
    print(json.dumps(dict(signed_demo_gets=len(calls),states=dict(Counter(r['state'] for r in results)))))


if __name__=='__main__':main()
