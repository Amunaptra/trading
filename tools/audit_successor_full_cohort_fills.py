"""Exact-ID frozen-cohort Demo audit; only authenticated GETs, no runtime writes."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3
import time


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(row, owner, responses):
    entry = owner['entry_order']
    exits = owner.get('exit_orders') or [owner['exit_order']]
    saved_orders = [entry]+exits
    if not 1 <= len(exits) <= 10: raise ValueError('exit_count_bound')
    if len({o['orderId'] for o in saved_orders}) != len(saved_orders): raise ValueError('duplicate_owner_order')
    errors=[]; fills=[]; verified=[]
    for saved in saved_orders:
        key=str(saved['orderId']); current=responses[key]['order']; trades=responses[key]['trades']
        if not isinstance(current,dict) or not isinstance(trades,list) or not 0<len(trades)<1000:
            errors.append('exact_response_unavailable:'+key); continue
        is_exit=saved is not entry
        if any((current.get('symbol')!=row['symbol'],current.get('orderId')!=saved['orderId'],
                current.get('clientOrderId')!=saved.get('clientOrderId'),current.get('side')!=saved['side'],
                current.get('status')!='FILLED',D(current['executedQty'])!=D(saved['executedQty']),
                current.get('positionSide','BOTH')!='BOTH',current.get('reduceOnly') is not is_exit)):
            errors.append('owned_order_mismatch:'+key)
        if any(t.get('orderId')!=saved['orderId'] or t.get('symbol')!=row['symbol']
               or t.get('side')!=saved['side'] or t.get('positionSide','BOTH')!='BOTH' for t in trades):
            errors.append('fill_identity:'+key)
        if len({t.get('id') for t in trades})!=len(trades): errors.append('duplicate_fill:'+key)
        if sum((D(t['qty']) for t in trades),D(0))!=D(current['executedQty']): errors.append('fill_quantity:'+key)
        if any(t.get('commissionAsset')!='USDT' for t in trades):errors.append('non_usdt_fee:'+key)
        fills.extend(trades);verified.append(current)
    gross=sum((D(f['realizedPnl']) for f in fills),D(0));fee=sum((D(f['commission']) for f in fills),D(0))
    if gross!=D(row['realized_pnl_usdt']):errors.append('canonical_gross_mismatch')
    if fee!=D(row['commission_usdt']):errors.append('canonical_fee_mismatch')
    if gross-fee!=D(row['net_pnl_usdt']):errors.append('canonical_net_excluding_funding_mismatch')
    if sum((D(o['executedQty']) for o in exits),D(0))!=D(entry['executedQty']):errors.append('nonflat_owned_quantity')
    side='BUY' if row['side']=='long' else 'SELL'
    if entry['side']!=side or any(o['side']==side for o in exits):errors.append('owned_direction_mismatch')
    return dict(candidate=row['successor_candidate_id'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        actual_gross=str(gross),actual_fee=str(fee),actual_net_excluding_funding=str(gross-fee),
        orders=verified,exact_fill_count=len(fills),passed=not errors,errors=errors)


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();root=a.root
    if a.output.exists():raise ValueError('new_cold_directory_required')
    cohort=root/'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json'
    prior=root/'research_lab/reports/successor_stop_owned_fills_20261009T185938Z.json'
    source=json.loads(cohort.read_bytes());old=json.loads(prior.read_bytes())
    rows=source['rows']
    if len(rows)!=100 or len({r['successor_candidate_id'] for r in rows})!=100:raise ValueError('frozen_100_required')
    cached={r['candidate']:r for r in old['rows']}
    if not old['passed'] or len(cached)!=12 or not all(r['passed'] and not r['errors'] for r in cached.values()):
        raise ValueError('prior_proof_invalid')
    owners={}
    with closing(sqlite3.connect((root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        for r in rows:
            v=db.execute('SELECT state,plan_hash,payload FROM reservations WHERE candidate=?',(r['successor_candidate_id'],)).fetchall()
            if len(v)!=1 or v[0][0]!='CLOSED' or v[0][1]!=r['plan_hash']:raise ValueError('exact_closed_owner_missing')
            owners[r['successor_candidate_id']]=json.loads(v[0][2])
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
    client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_bytes()))
    original=client._request;calls=[]
    def get_only(method,base,path,*args,**kwargs):
        if method!='GET' or base!=DEMO or path not in ('/fapi/v1/order','/fapi/v1/userTrades'):
            raise ValueError('strict_demo_get_only')
        calls.append(path);return original(method,base,path,*args,**kwargs)
    client._request=get_only
    a.output.mkdir();results=[]
    for r in rows:
        cid=r['successor_candidate_id'];owner=owners[cid]
        if cid in cached:
            c=cached[cid]
            if (c['symbol'],c['side'],c['outcome'],D(c['actual_gross']),D(c['actual_fee']),D(c['actual_net_excluding_funding']))!=(
                r['symbol'],r['side'],r['outcome'],D(r['realized_pnl_usdt']),D(r['commission_usdt']),D(r['net_pnl_usdt'])):
                raise ValueError('prior_canonical_identity_mismatch')
            results.append(dict(c,evidence_origin='REUSED_PRIOR_EXACT_ID_AUDIT'));continue
        responses={};unavailable=[]
        for saved in [owner['entry_order']]+(owner.get('exit_orders') or [owner['exit_order']]):
            pair={}
            for label,path in (('order','/fapi/v1/order'),('trades','/fapi/v1/userTrades')):
                params=dict(symbol=r['symbol'],orderId=saved['orderId'])
                if label=='trades':params['limit']=1000
                answer=client.demo_get(path,params);time.sleep(.2)
                pair[label]=answer.get('data') if answer.get('ok') is True else None
                if pair[label] is None:unavailable.append(dict(order_id=saved['orderId'],kind=label,http_status=answer.get('http_status'),code=(answer.get('error') or {}).get('code')))
            responses[str(saved['orderId'])]=pair
        try:result=compare(r,owner,responses)
        except (ValueError,KeyError,TypeError) as exc:
            result=dict(candidate=cid,symbol=r['symbol'],side=r['side'],outcome=r['outcome'],passed=False,errors=[type(exc).__name__])
        result.update(evidence_origin='NEW_EXACT_ID_DEMO_GET',unavailable=unavailable)
        evidence=dict(row=r,owner_orders=dict(entry_order=owner['entry_order'],
            exit_orders=owner.get('exit_orders') or [owner['exit_order']]),responses=responses,result=result)
        with (a.output/(cid+'.json')).open('x') as f:json.dump(evidence,f,indent=2)
        results.append(result)
        print(json.dumps(dict(completed=len(results),symbol=r['symbol'],passed=result['passed'],errors=result['errors'])),flush=True)
    report=dict(at_utc=datetime.now(timezone.utc).isoformat(),rows=results,source_sha256=sha(cohort),prior_proof_sha256=sha(prior),
        reused=len(cached),new_audits=len(rows)-len(cached),exchange_gets=len(calls),request_counts=dict(Counter(calls)),
        exchange_writes=0,runtime_writes=0,funding_accounting_proven=False,passed=all(r['passed'] for r in results),
        implementation_sha256=sha(Path(__file__)))
    with (a.output/'report.json').open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps(dict(report=str(a.output/'report.json'),passed=report['passed'],gets=len(calls))),flush=True)
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':main()
