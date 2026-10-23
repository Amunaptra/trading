"""Bounded read-only join diagnosis. Never edits identity or financial rows."""
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import time
from execution_layer_v4.src.successor_funding_projection import index_receipt,amount,timestamp


def load(path):
    with path.open('rb') as stream:raw=stream.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError('bounded_join_evidence_required')
    return json.loads(raw)


def audit(root):
    receipt=load(root/'research_lab/runtime/successor_funding/latest.json')
    owners,asof=index_receipt(receipt,int(time.time()*1000))
    model=load(root/'research_lab/reports/v4_closed_trades_db_read_model.json')
    if model.get('ok') is not True or model.get('parity',{}).get('ok') is not True:
        raise ValueError('canonical_parity_required')
    counts=Counter();examples={};mismatch_totals=Counter()
    for row in model['closed_trades']:
        cid=row.get('successor_candidate_id')
        if not cid:
            counts['NOT_SUCCESSOR_OWNER_ROW']+=1;continue
        owner=owners.get(cid)
        differences={}
        if owner is None:reason='NO_RECEIPT_OWNER'
        elif owner.get('status') not in ('CLOSED_RECONCILED','CLOSED_HISTORICAL_RECONCILED'):
            reason='OWNER_'+str(owner.get('status'))
        else:
            for field,expected in (('symbol',owner.get('symbol')),('plan_hash',owner.get('plan_hash')),
                                   ('status','closed')):
                if row.get(field)!=expected:differences[field]=[row.get(field),expected]
            for field,expected in (('opened_at',owner.get('start_ms')),('closed_at',owner.get('end_ms'))):
                actual=timestamp(row.get(field))
                if field=='opened_at' and 'entry_update_ms' in owner and actual==owner['entry_update_ms']:
                    continue
                if actual!=expected:differences[field]=[row.get(field),actual,expected]
            try:
                if amount(row.get('qty'))!=amount(owner.get('entry_quantity')):
                    differences['qty']=[row.get('qty'),owner.get('entry_quantity')]
            except ValueError:differences['qty']=['INVALID_DECIMAL']
            reason='IDENTITY_FIELDS_MISMATCH' if differences else 'EXACT_JOIN'
        counts[reason]+=1
        for field in differences:mismatch_totals[field]+=1
        if reason!='EXACT_JOIN' and len(examples.setdefault(reason,[]))<8:
            examples[reason].append(dict(candidate_id=cid,symbol=row.get('symbol'),
                synthetic=row.get('synthetic_test'),differences=differences))
    return dict(status='READ_ONLY_DIAGNOSIS',asof_ms=asof,counts=dict(counts),
        mismatch_fields=dict(mismatch_totals),examples=examples,exchange_requests=0,
        financial_writes=0,identity_rules_changed=False)


def main():
    root=Path('/srv/ai-server/trading');result=audit(root)
    path=root/'research_lab/reports'/('successor_funding_join_audit_'+
        datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    with path.open('x') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
    print(json.dumps(dict(report=str(path),**result),ensure_ascii=False))


if __name__=='__main__':main()
