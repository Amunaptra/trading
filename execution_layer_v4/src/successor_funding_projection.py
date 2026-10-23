"""Pure as-of funding display projection; never edits canonical trade PnL."""
from datetime import datetime,timezone
from decimal import Decimal, InvalidOperation
import json


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError('timezone_required')
        delta=parsed.astimezone(timezone.utc)-datetime(1970,1,1,tzinfo=timezone.utc)
        return (delta.days*86400+delta.seconds)*1000+delta.microseconds//1000
    except (ValueError, TypeError, OverflowError):
        return None


def amount(value):
    try:
        result=Decimal(str(value))
        if not result.is_finite():
            raise ValueError('finite_amount_required')
        return result
    except (InvalidOperation, TypeError):
        raise ValueError('decimal_required') from None


def index_receipt(receipt, now_ms):
    """A stale/partial/bad receipt can never turn missing funding into zero."""
    version=receipt.get('schema_version')
    if (version not in ('successor_demo_income_reconciliation_v1','successor_demo_income_reconciliation_v2')
            or receipt.get('environment')!='binance_futures_demo'
            or receipt.get('query_complete') is not True
            or receipt.get('exchange_writes')!=0 or receipt.get('ledger_writes')!=0
            or receipt.get('closed_pnl_changed') is not False):
        raise ValueError('complete_read_only_demo_receipt_required')
    asof=receipt.get('window_end_ms');start=receipt.get('window_start_ms')
    if (type(now_ms) is not int or type(asof) is not int or type(start) is not int
            or not 0<start<=asof or not 0<=now_ms-asof<=900000
            or asof-start>30*86400000):
        raise ValueError('fresh_bounded_receipt_required')
    owners=receipt.get('owners')
    if not isinstance(owners,list) or len(owners)>10000:
        raise ValueError('bounded_owner_list_required')
    index={}; transactions={}
    for owner in owners:
        cid=owner.get('candidate_id')
        if not isinstance(cid,str) or not cid or cid in index:
            raise ValueError('unique_owner_required')
        index[cid]=owner
        historical=owner.get('status')=='CLOSED_HISTORICAL_RECONCILED'
        if owner.get('status') not in ('CLOSED_RECONCILED','CLOSED_HISTORICAL_RECONCILED') or owner.get('state')!='CLOSED':
            continue  # Unknown/ambiguous/open data remains visibly unverified.
        lower=1 if historical else start
        if (type(owner.get('start_ms')) is not int or type(owner.get('end_ms')) is not int
                or not lower<=owner['start_ms']<=owner['end_ms']<=asof):
            raise ValueError('covered_owner_interval_required')
        if historical:
            ev=owner.get('coverage_evidence') or {}
            if (version!='successor_demo_income_reconciliation_v2'
                    or ev.get('kind')!='COMPLETE_DURABLE_INTERVAL'
                    or ev.get('start_ms')!=owner['start_ms'] or ev.get('end_ms')!=owner['end_ms']
                    or type(ev.get('evidence_origin_ms')) is not int
                    or not 0<ev['evidence_origin_ms']<=asof
                    or ev.get('final_settlement') is not False):
                raise ValueError('exact_historical_coverage_required')
        if 'entry_update_ms' in owner:
            if (type(owner['entry_update_ms']) is not int
                    or not owner['start_ms']<=owner['entry_update_ms']<=owner['end_ms']
                    or type(owner.get('entry_order_id')) is not int or owner['entry_order_id']<=0
                    or owner.get('entry_order_status') not in ('FILLED','EXPIRED','CANCELED')):
                raise ValueError('exact_owned_terminal_entry_update_required')
        events=owner.get('transactions')
        if not isinstance(events,list):raise ValueError('transaction_list_required')
        cash=Decimal(0)
        for event in events:
            identity=event.get('tran_id');stamp=event.get('time_ms')
            if (not isinstance(identity,str) or not identity.isdigit() or int(identity)<=0
                    or identity in transactions or event.get('symbol')!=owner.get('symbol')
                    or type(stamp) is not int or not owner['start_ms']<=stamp<=owner['end_ms']):
                raise ValueError('unique_exact_income_identity_required')
            transactions[identity]=cid;cash+=amount(event.get('income_usdt'))
        if cash!=amount(owner.get('funding_cash_flow_usdt')) or -cash!=amount(owner.get('funding_fee_usdt')):
            raise ValueError('income_sum_and_fee_sign_required')
    return index,asof


def project(row,index,asof):
    out=dict(row)
    owner=index.get(row.get('successor_candidate_id'))
    if not owner or owner.get('status') not in ('CLOSED_RECONCILED','CLOSED_HISTORICAL_RECONCILED') or owner.get('state')!='CLOSED':
        return out
    try:
        opened=timestamp(row.get('opened_at'))
        # Different clock semantics, not a tolerance: exact exchange order
        # creation OR exact owned terminal update, with all other joins unchanged.
        created_match=opened==owner.get('start_ms')
        terminal_match=('entry_update_ms' in owner and opened==owner['entry_update_ms'])
        matches=(row.get('status')=='closed' and row.get('symbol')==owner.get('symbol')
                 and isinstance(row.get('plan_hash'),str) and row['plan_hash']==owner.get('plan_hash')
                 and (created_match or terminal_match)
                 and timestamp(row.get('closed_at'))==owner.get('end_ms')
                 and amount(row.get('qty'))==amount(owner.get('entry_quantity')))
        if not matches:return out
        net=amount(row.get('net_pnl_usdt'));cash=amount(owner['funding_cash_flow_usdt'])
    except ValueError:
        return out
    out['funding_reconciliation']=dict(status='RECONCILED_AS_OF',asof_ms=asof,
        funding_cash_flow_usdt=str(cash),funding_fee_usdt=str(-cash),
        net_including_funding_asof_usdt=str(net+cash),
        transaction_ids=[e['tran_id'] for e in owner['transactions']],
        final_settlement=False,canonical_net_pnl_unchanged=True)
    out['funding_reconciliation']['entry_time_join_basis']=(
        'ORDER_CREATED_TIME_EXACT' if created_match else 'ORDER_TERMINAL_UPDATE_TIME_EXACT')
    if owner['status']=='CLOSED_HISTORICAL_RECONCILED':
        out['funding_reconciliation'].update(status='RECONCILED_HISTORICAL',
            evidence_origin_ms=owner['coverage_evidence']['evidence_origin_ms'],
            covered_until_ms=owner['end_ms'])
    return out


def load_snapshot(root,now_ms):
    path=root/'research_lab/runtime/successor_funding/latest.json'
    try:
        with path.open('rb') as stream:raw=stream.read(8*1024*1024+1)
        if len(raw)>8*1024*1024:raise ValueError('snapshot_exceeds_bound')
        index,asof=index_receipt(json.loads(raw),now_ms)
        return index,asof,'VALIDATED_AS_OF'
    except FileNotFoundError:
        return {},None,'ABSENT'
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {},None,'STALE_OR_INVALID_NOT_APPLIED'


def display_evidence(row,now_ms):
    """Even a cached UI row must not declare an expired receipt fresh."""
    value=row.get('funding_reconciliation')
    if not isinstance(value,dict):return None
    asof=value.get('asof_ms')
    try:
        if (value.get('status') not in ('RECONCILED_AS_OF','RECONCILED_HISTORICAL') or type(asof) is not int
                or not 0<=now_ms-asof<=900000 or value.get('final_settlement') is not False
                or value.get('canonical_net_pnl_unchanged') is not True):return None
        if value['status']=='RECONCILED_HISTORICAL':
            if (type(value.get('evidence_origin_ms')) is not int
                    or not 0<value['evidence_origin_ms']<=asof
                    or value.get('covered_until_ms')!=timestamp(row.get('closed_at'))):return None
        cash=amount(value.get('funding_cash_flow_usdt'))
        if (-cash!=amount(value.get('funding_fee_usdt'))
                or amount(row.get('net_pnl_usdt'))+cash!=amount(value.get('net_including_funding_asof_usdt'))):return None
        return dict(value)
    except ValueError:return None
