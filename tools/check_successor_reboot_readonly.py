"""Actual Demo/account and bounded attempt reads. No writes or Consumer init."""
from collections import Counter
from datetime import datetime,timezone,timedelta
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import time
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway,data

ROOT=Path('/srv/ai-server/trading')
LOCAL=timezone(timedelta(hours=3))
def local(stamp):return datetime.fromtimestamp(stamp/1000,LOCAL).isoformat() if stamp else None
def read_db(name,query,args=()):
    with sqlite3.connect('file:'+(ROOT/'execution_layer_v4/runtime'/name).as_posix()+'?mode=ro',uri=True,timeout=2) as db:
        return [dict(json.loads(row[0]),**({'state':row[1]} if len(row)>1 else {})) for row in db.execute(query,args)]
def main():
    now=int(time.time()*1000)
    settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    gateway=DemoGateway(settings)
    errors=[]
    try:account=gateway.account(deadline_ms=now+12000)
    except ValueError as exc:
        errors.append(str(exc))
        # Diagnostic read only, outside every plan: retain the initial failure
        # and try the existing normal read timeout, never change live policy.
        try:account=gateway.account()
        except ValueError as exc:errors.append(str(exc));account=None
    positions=[row for row in account['positions'] if Decimal(row['positionAmt'])!=0] if account else None
    try:orders=data(gateway.client.open_algo_orders())
    except ValueError as exc:errors.append(str(exc));orders=None
    if isinstance(orders,dict):orders=orders.get('orders',[])
    activation=json.loads((ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    reservations=read_db('successor_reservations_v2.sqlite3',
        'SELECT payload,state FROM reservations WHERE state IN (?,?,?,?)',('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED'))
    attempts=read_db('successor_attempts_v2.sqlite3','SELECT payload FROM attempts ORDER BY finished DESC LIMIT 128')
    boundary=1791215440000
    recent=[row for row in attempts if row['finished_at_ms']>=boundary]
    summaries=[]
    for row in recent:
        trace=row.get('preparation_trace',{});quote=trace.get('quote',{})
        summaries.append(dict(symbol=row['symbol'],time=local(row['finished_at_ms']),status=row['status'],
            reason=row.get('reason'),candidate=row['candidate_id'],spread_bp=quote.get('spread_bp'),
            original_spread_cap=quote.get('spread_limit_bp'),quote_transport=quote.get('transport'),
            quote_age_ms=quote.get('age_ms'),phases=trace.get('stages'),
            deadline_headroom_ms=row['original_expires_at_ms']-row['finished_at_ms']))
    all_reservations=read_db('successor_reservations_v2.sqlite3','SELECT payload,state FROM reservations ORDER BY rowid DESC LIMIT 32')
    natural=[]
    for row in all_reservations:
        if row.get('signal_plan',{}).get('synthetic_test') is True:continue
        plan=row.get('signal_plan',{});entry=row.get('entry_order',{})
        if entry.get('time',0)<boundary:continue
        natural.append(dict(symbol=row.get('symbol'),candidate_id=row.get('candidate_id'),
            state=row.get('state',row.get('status')),side=plan.get('side'),entry_order_id=entry.get('orderId'),
            entry_time=local(entry.get('time')),entry_after_close_ms=entry.get('time',0)-plan.get('close_time',0),
            verified_protection_count=len(row.get('verified_protection',[])),
            protection_update_times=[local(leg.get('updateTime')) for leg in row.get('verified_protection',[])],
            exit_order={key:row.get('exit_order',{}).get(key) for key in ('orderId','status','time','avgPrice','executedQty')},
            stop=plan.get('stop_price'),target=plan.get('target_price')))
    proof=dict(checked_at=datetime.now(timezone.utc).isoformat(),read_only=True,
        environment=settings['environment'],authenticated_read_errors=errors,position_count=len(positions) if positions is not None else None,
        positions=[dict(symbol=row['symbol'],side='long' if Decimal(row['positionAmt'])>0 else 'short',
            qty=row['positionAmt'],entry=row['entryPrice'],
            protection_types=[leg.get('orderType',leg.get('type')) for leg in orders or [] if leg.get('symbol')==row['symbol']]) for row in positions] if positions is not None else None,
        open_regular_order_count=len(account['entry_orders']) if account else None,open_algo_order_count=len(orders) if orders is not None else None,
        active_reservation_count=len(reservations),orders_enabled=activation['orders_enabled'],
        original_deadline_ms=15000,max_quote_age_ms=activation['max_quote_age_ms'],
        max_demo_spread_bp=activation['max_demo_spread_bp'],attempt_count_since_repair=len(recent),
        status_counts=dict(Counter(row['status'] for row in recent)),
        reason_counts=dict(Counter(row.get('reason','PROTECTED_OPEN') for row in recent)),
        attempts=summaries,natural_reservations=natural)
    print(json.dumps(proof,indent=2))
if __name__=='__main__':main()
