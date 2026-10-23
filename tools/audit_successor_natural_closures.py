"""Cold, bounded GET-only reconciliation of five natural closures.

No production source/config/runtime changes. Net comparison is trading PnL
minus commission only; this does NOT prove settlement funding accounting.
"""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import time
from urllib.request import urlopen

ROOT = Path('/srv/ai-server/trading')


def read_json(path, limit=8*1048576):
    with path.open('rb') as stream:
        raw=stream.read(limit+1)
    if len(raw)>limit:
        raise ValueError('closure_audit_input_bound')
    return json.loads(raw)


def compare(row, owner, orders, trades, ui_rows):
    symbol=row['symbol']
    entry=owner['entry_order']
    exits=owner['exit_orders']
    ids=[entry['orderId']]+[order['orderId'] for order in exits]
    errors=[]
    if len(ids)!=len(set(ids)):
        errors.append('duplicate_owned_order_id')
    expected={entry['orderId']:entry,**{order['orderId']:order for order in exits}}
    matched=[]
    seen=set()
    for trade in trades:
        if trade.get('orderId') not in expected:
            continue
        if trade['symbol']!=symbol or trade.get('positionSide','BOTH')!='BOTH':
            errors.append('trade_identity_mismatch')
            continue
        if trade['id'] in seen:
            errors.append('duplicate_exchange_trade_id')
            continue
        seen.add(trade['id']);matched.append(trade)
    for oid,saved in expected.items():
        current=orders[oid]
        if (current.get('symbol')!=symbol or current.get('side')!=saved['side']
                or current.get('clientOrderId')!=saved['clientOrderId']
                or current.get('status')!='FILLED'
                or Decimal(current['executedQty'])!=Decimal(saved['executedQty'])):
            errors.append('exact_owned_order_mismatch')
        selected=[trade for trade in matched if trade['orderId']==oid]
        if sum((Decimal(t['qty']) for t in selected),Decimal(0))!=Decimal(saved['executedQty']):
            errors.append('fill_quantity_not_fully_observed')
        if any(t['side']!=saved['side'] for t in selected):
            errors.append('fill_side_mismatch')
    if any(t.get('commissionAsset')!='USDT' for t in matched):
        errors.append('non_usdt_commission_requires_conversion')
    gross=sum((Decimal(t['realizedPnl']) for t in matched),Decimal(0))
    commission=sum((Decimal(t['commission']) for t in matched),Decimal(0))
    checks=dict(realized_pnl=gross==Decimal(row['realized_pnl_usdt']),
        commission=commission==Decimal(row['commission_usdt']),
        net_excluding_funding=gross-commission==Decimal(row['net_pnl_usdt']),
        exit_quantity=sum((Decimal(o['executedQty']) for o in exits),Decimal(0))==Decimal(entry['executedQty']),
        closure_progress=owner['exit_progress'].get('closure_ready') is True
            and Decimal(owner['exit_progress']['remaining_quantity'])==0)
    ui=[r for r in ui_rows if r.get('plan_hash')==row['plan_hash']]
    checks['ui_unique_exact_row']=len(ui)==1 and all(str(ui[0].get(k))==str(row.get(k))
        for k in ('symbol','side','realized_pnl_usdt','commission_usdt','net_pnl_usdt'))
    errors.extend(name for name,passed in checks.items() if not passed)
    closed=datetime.fromisoformat(row['closed_at'])
    materialized=datetime.fromisoformat(row['db_materialized_at'])
    return dict(symbol=symbol,candidate_id=row['successor_candidate_id'],plan_hash=row['plan_hash'],
        outcome=row['outcome'],entry_order_id=entry['orderId'],exit_order_ids=ids[1:],
        exact_fill_count=len(matched),gross=str(gross),commission=str(commission),
        net_excluding_funding=str(gross-commission),checks=checks,errors=errors,passed=not errors,
        closed_to_db_seconds=round((materialized-closed).total_seconds(),6))


def main():
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport,DEMO
    report=read_json(ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json')
    if report.get('ok') is not True or report['parity'].get('ok') is not True:
        raise ValueError('canonical_db_parity_required')
    rows=[r for r in report['closed_trades'] if r.get('engine')=='cpc_successor_entry_v2'
          and r.get('evaluation_eligible') is True][:5]
    if len(rows)!=5:
        raise ValueError('five_natural_closures_required')
    with urlopen('http://192.168.100.197:8094/api/snapshot',timeout=8) as response:
        raw=response.read(4*1048576+1)
    if len(raw)>4*1048576:
        raise ValueError('ui_snapshot_bound')
    ui=json.loads(raw)
    ui_rows=ui['closed_trades_all']
    client=DemoTransport(read_json(ROOT/'execution_layer_v4/config/settings.json'))
    calls=[]
    original=client._request
    def get_only(method,base,path,*args,**kwargs):
        if method!='GET' or base!=DEMO:
            raise ValueError('closure_audit_get_only')
        calls.append(path)
        return original(method,base,path,*args,**kwargs)
    client._request=get_only
    def get(path,params):
        answer=client.demo_get(path,params)
        if answer.get('ok') is not True:
            raise ValueError('authenticated_closure_read_unavailable')
        return answer['data']
    results=[]
    ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True)) as db:
        owners=[]
        for row in rows:
            values=db.execute('SELECT state,plan_hash,payload FROM reservations WHERE candidate=?',
                              (row['successor_candidate_id'],)).fetchall()
            if len(values)!=1 or values[0][0]!='CLOSED' or values[0][1]!=row['plan_hash']:
                raise ValueError('exact_closed_owner_required')
            owners.append(json.loads(values[0][2]))
    for row,owner in zip(rows,owners):
        exact=[owner['entry_order']]+owner['exit_orders']
        if not 1<=len(owner['exit_orders'])<=10:
            raise ValueError('bounded_exact_exit_set_required')
        orders={o['orderId']:get('/fapi/v1/order',dict(symbol=row['symbol'],orderId=o['orderId'])) for o in exact}
        trades=get('/fapi/v1/userTrades',dict(symbol=row['symbol'],limit=1000))
        if not isinstance(trades,list) or len(trades)>=1000:
            raise ValueError('bounded_complete_trade_window_required')
        results.append(compare(row,owner,orders,trades,ui_rows))
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),passed=all(r['passed'] for r in results),
        environment='binance_futures_demo',exchange_writes=0,exchange_gets=len(calls),
        request_counts=dict(Counter(calls)),natural_closures=results,db_parity=report['parity'],
        funding_accounting_proven=False,partial_exit_acceptance_proven=False,overall_goal_complete=False)
    path=ROOT/'research_lab/reports'/('successor_natural_closures_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,indent=2)+'\n')
    print(json.dumps(dict(report=str(path),**proof)),flush=True)
    if not proof['passed']:
        raise SystemExit(1)


if __name__=='__main__':
    main()
