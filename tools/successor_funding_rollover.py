"""Revalidate current owners against durable cold coverage, not cached owners."""
from decimal import Decimal
from tools.reconcile_successor_funding import reconcile


def reconcile_history(history, owners, *, start_ms, end_ms, recent_incomes,
                      blocked_symbols=()):
    if not owners:raise ValueError('current_verified_owners_required')
    coverage={};events={}
    for owner in owners:
        value=history.interval(owner['start_ms'],owner['end_ms'])
        coverage[owner['candidate_id']]=value
        for event in value['transactions']:
            key=event['tran_id']
            raw=dict(tranId=int(key),symbol=event['symbol'],time=event['time_ms'],
                     income=event['income_usdt'],incomeType='FUNDING_FEE',asset='USDT')
            if key in events and events[key]!=raw:raise ValueError('conflicting_history_event')
            events[key]=raw
    for raw in recent_incomes:
        key=str(raw['tranId'])
        if key in events:
            old=events[key]
            if (old['symbol']!=raw['symbol'] or old['time']!=raw['time']
                    or Decimal(old['income'])!=Decimal(raw['income'])):
                raise ValueError('conflicting_recent_history_event')
        else:events[key]=raw
    report=reconcile(owners,list(events.values()),
        start_ms=min(start_ms,min(o['start_ms'] for o in owners)),
        end_ms=end_ms,complete=True,blocked_symbols=blocked_symbols)
    report.update(schema_version='successor_demo_income_reconciliation_v2',
                  window_start_ms=start_ms,window_end_ms=end_ms)
    for owner in report['owners']:
        evidence=coverage[owner['candidate_id']]
        if evidence['status']!='VERIFIED_HISTORICAL_INTERVAL':
            owner.update(status='MISSING_HISTORY_COVERAGE',funding_cash_flow_usdt=None,
                         funding_fee_usdt=None)
        elif owner['status']=='CLOSED_RECONCILED' and owner['start_ms']<start_ms:
            owner.update(status='CLOSED_HISTORICAL_RECONCILED',
                coverage_evidence=dict(start_ms=owner['start_ms'],end_ms=owner['end_ms'],
                    evidence_origin_ms=evidence['evidence_observed_ms'],
                    kind='COMPLETE_DURABLE_INTERVAL',final_settlement=False))
    return report
