"""Read-only Demo income reconciliation. Never edits trade PnL or order state."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sqlite3
import time
import uuid


def decimal(value):
    try:
        result=Decimal(str(value))
        if not result.is_finite():raise ValueError('non_finite_income')
        return result
    except (InvalidOperation,TypeError):
        raise ValueError('invalid_decimal') from None


def owner_interval(row, asof_ms):
    p=row['payload'];entry=p.get('entry_order') or {}
    if decimal(entry.get('executedQty',0))<=0:return None
    start=entry.get('time')
    if type(start) is not int or not 0<start<=asof_ms:
        raise ValueError('verified_entry_time_required')
    if entry.get('symbol')!=row['symbol'] or entry.get('positionSide','BOTH')!='BOTH':
        raise ValueError('entry_identity_mismatch')
    if type(entry.get('orderId')) is not int or entry['orderId']<=0:
        raise ValueError('verified_entry_identity_required')
    intent=p.get('intent') or {}
    if (intent.get('entry_order_id')!=entry.get('orderId') or intent.get('symbol')!=row['symbol']
            or entry.get('side')!=('BUY' if intent.get('side')=='long' else 'SELL' if intent.get('side')=='short' else None)):
        raise ValueError('durable_entry_owner_required')
    if row['state']=='CLOSED':
        exits=p.get('exit_orders') or [p.get('exit_order') or {}]
        if not exits or any(x.get('symbol')!=row['symbol'] or x.get('status')!='FILLED'
                or x.get('reduceOnly') not in (True,'true')
                or type(x.get('updateTime')) is not int or type(x.get('orderId')) is not int
                or x['orderId']<=0 or x.get('side')!=('SELL' if entry['side']=='BUY' else 'BUY') for x in exits):
            raise ValueError('closed_exit_time_required')
        if len({x['orderId'] for x in exits})!=len(exits):raise ValueError('duplicate_exit_identity')
        if sum((decimal(x.get('executedQty',0)) for x in exits),Decimal(0))!=decimal(entry['executedQty']):
            raise ValueError('conserved_closed_quantity_required')
        end=max(x['updateTime'] for x in exits)
        if not start<=end<=asof_ms:raise ValueError('closed_interval_invalid')
    elif row['state']=='FILLED':end=asof_ms
    else:raise ValueError('unsettled_filled_owner_state')
    result=dict(candidate_id=row['candidate'],symbol=row['symbol'],state=row['state'],
        start_ms=start,end_ms=end,synthetic=bool((p.get('signal_plan') or {}).get('synthetic_test')),
        external_intervention=bool(p.get('external_closure')),entry_order_id=entry['orderId'],
        entry_quantity=str(decimal(entry['executedQty'])),plan_hash=intent.get('plan_hash'),
        exit_order_ids=[x['orderId'] for x in exits] if row['state']=='CLOSED' else [])
    update=entry.get('updateTime')
    if (entry.get('status') in ('FILLED','EXPIRED','CANCELED') and type(update) is int
            and start<=update<=end):
        result.update(entry_update_ms=update,entry_order_status=entry['status'])
    return result


def reconcile(owners, incomes, *, start_ms, end_ms, complete, blocked_symbols=()):
    if type(start_ms) is not int or type(end_ms) is not int or not 0<start_ms<=end_ms:
        raise ValueError('valid_query_window_required')
    unique={};duplicates=0
    for row in incomes:
        transaction=row.get('tranId');stamp=row.get('time')
        if (type(transaction) is not int or transaction<=0 or type(stamp) is not int
                or not start_ms<=stamp<=end_ms or row.get('incomeType')!='FUNDING_FEE'
                or row.get('asset')!='USDT' or not isinstance(row.get('symbol'),str)):
            raise ValueError('income_identity_or_window_invalid')
        income=str(decimal(row['income']))
        # Exchange IDs exceed JavaScript's exact integer range; retain as text.
        safe=dict(tran_id=str(transaction),symbol=row['symbol'],time_ms=stamp,income_usdt=income)
        if transaction in unique:
            if safe!=unique[transaction]:raise ValueError('conflicting_income_transaction')
            duplicates+=1
        unique[transaction]=safe
    ids=[o['candidate_id'] for o in owners]
    if len(set(ids))!=len(ids):raise ValueError('duplicate_owner_identity')
    assigned={identity:[] for identity in ids};unallocated=[];ambiguous=set()
    for event in unique.values():
        matches=[o for o in owners if o['symbol']==event['symbol']
                 and o['start_ms']<=event['time_ms']<=o['end_ms']]
        if len(matches)==1:assigned[matches[0]['candidate_id']].append(event)
        else:
            unallocated.append(dict(event,reason='AMBIGUOUS_OWNER' if matches else 'NO_KNOWN_OWNER'))
            ambiguous.update(o['candidate_id'] for o in matches)
    result=[]
    for owner in owners:
        transactions=assigned[owner['candidate_id']]
        covered=complete and start_ms<=owner['start_ms']<=owner['end_ms']<=end_ms
        status=('AMBIGUOUS' if owner['candidate_id'] in ambiguous or owner['symbol'] in blocked_symbols else
                'INCOMPLETE_QUERY' if not covered else
                'CLOSED_RECONCILED' if owner['state']=='CLOSED' else 'OPEN_ACCRUAL_ONLY')
        cash=sum((decimal(x['income_usdt']) for x in transactions),Decimal(0))
        trusted=covered and status!='AMBIGUOUS'
        result.append(dict(owner,status=status,funding_cash_flow_usdt=str(cash) if trusted else None,
            # Positive fee is debit; positive income is credit. Never mix signs.
            funding_fee_usdt=str(-cash) if trusted else None,transactions=transactions))
    return dict(schema_version='successor_demo_income_reconciliation_v1',
        window_start_ms=start_ms,window_end_ms=end_ms,query_complete=complete,
        income_rows=len(incomes),unique_income_rows=len(unique),duplicate_rows=duplicates,
        owners=result,unallocated_income=unallocated,exchange_writes=0,
        ledger_writes=0,closed_pnl_changed=False,
        economic_validation=False)


def collect(root):
    """Bounded cold GET pages and evidence journal; ownership is read-only."""
    settings=json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    if settings.get('environment')!='binance_futures_demo' or settings.get('base_url')!='https://demo-fapi.binance.com':
        raise ValueError('authenticated_demo_only')
    asof=int(time.time()*1000);dbpath=root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect('file:'+str(dbpath)+'?mode=ro',uri=True)) as db:
        rows=db.execute('SELECT candidate,symbol,state,payload FROM reservations').fetchall()
    owners=[];invalid=[]
    for cid,symbol,state,raw in rows:
        try:
            value=owner_interval(dict(candidate=cid,symbol=symbol,state=state,payload=json.loads(raw)),asof)
            if value:owners.append(value)
        except ValueError as exc:invalid.append(dict(candidate_id=cid,symbol=symbol,reason=str(exc)))
    if not owners:raise ValueError('no_verified_filled_owners')
    from tools.successor_funding_history import FundingHistory,seed_receipt
    from tools.successor_income_pages import query_income
    from tools.successor_funding_rollover import reconcile_history
    directory=root/'research_lab/runtime/successor_funding'
    directory.mkdir(parents=True,exist_ok=True)
    history=FundingHistory(directory/'successor_funding_history.sqlite3')
    from execution_layer_v4.src.binance_client import BinanceClient
    try:
        client=BinanceClient(dict(settings,private_get_retry={'attempts':1}))
        latest=history.db.execute('SELECT MAX(end_ms) FROM coverage').fetchone()[0]
        if latest is None and (directory/'latest.json').exists():
            with (directory/'latest.json').open('rb') as stream:raw=stream.read(8*1024*1024+1)
            if len(raw)>8*1024*1024:raise ValueError('bounded_seed_receipt_required')
            seed=json.loads(raw)
            if seed.get('schema_version')=='successor_demo_income_reconciliation_v2':
                raise ValueError('history_journal_restore_required')
            seed_receipt(history,seed,asof)
            latest=history.db.execute('SELECT MAX(end_ms) FROM coverage').fetchone()[0]
        if latest is not None and latest>asof:raise ValueError('funding_clock_regression')
        # Re-read the entire bounded recent window: no unsupported assumption
        # that funding corrections can only arrive within a 24-hour overlap.
        start=max(min(x['start_ms'] for x in owners),asof-30*86400000)
        incomes,page_proof=query_income(client.signed_get,start_ms=start,end_ms=asof)
        source=hashlib.sha256(json.dumps(incomes,sort_keys=True).encode()).hexdigest()
        history.commit(incomes,start_ms=start,end_ms=asof,observed_ms=asof,
                       complete=page_proof['query_complete'],source_sha256=source)
        report=reconcile_history(history,owners,start_ms=start,end_ms=asof,
            recent_incomes=incomes,blocked_symbols={r['symbol'] for r in invalid})
        report.update(page_proof=page_proof,funding_journal='DURABLE_COLD_EVIDENCE',
                      funding_evidence_writes=True)
    finally:history.close()
    report.update(invalid_owners=invalid,invalid_owner_count=len(invalid),
        collected_at_utc=datetime.now(timezone.utc).isoformat(),environment='binance_futures_demo',
        income_response_sha256=hashlib.sha256(json.dumps(incomes,sort_keys=True).encode()).hexdigest(),
        source_code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    # Immutable report only. Canonical PnL, SQLite ownership and activation untouched.
    path=root/'research_lab/reports'/('successor_funding_reconciliation_'+
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]+'.json')
    with path.open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return path,report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('/srv/ai-server/trading'))
    args=parser.parse_args();path,report=collect(args.root)
    counts={}
    for owner in report['owners']:counts[owner['status']]=counts.get(owner['status'],0)+1
    print(json.dumps(dict(report=str(path),statuses=counts,income_rows=report['income_rows'],
        unallocated=len(report['unallocated_income']),invalid_owners=report['invalid_owner_count'],query_complete=report['query_complete'])))


if __name__=='__main__':main()
