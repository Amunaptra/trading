"""All native entries at selected clocks: source paths versus selection stage.

PUBLIC 2R/SL contacts are diagnostics, NOT V4 management, executable fills,
cost-adjusted returns, independent trades or portfolio performance.
"""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_signal_price_paths import path
from tools.analyze_successor_latest_cash_execution import inspect


def analyze(source):
    rows=source['rows'];ids={r['candidate'] for r in rows}
    if len(ids)!=len(rows):raise ValueError('duplicate_candidate')
    if sum(source['source_status_counts'].values())!=2*source['expected_pattern_pairs']:
        raise ValueError('whole_universe_denominator')
    owners={r['candidate']:r for r in source['owners']};attempts={r['candidate']:r for r in source['attempts']}
    cash={r['successor_candidate_id']:r for r in source['canonical_cash']}
    if len(owners)!=len(source['owners']) or len(attempts)!=len(source['attempts']) or len(cash)!=len(source['canonical_cash']):
        raise ValueError('duplicate_journal_or_cash')
    if not(set(owners)|set(attempts)|set(cash))<=ids or not set(cash)<=set(owners):raise ValueError('foreign_journal_or_unowned_cash')
    measured=[];reason_counts=Counter()
    for row in rows:
        cid=row['candidate'];native=row['native'];own=owners.get(cid);attempt=attempts.get(cid);canonical=cash.get(cid)
        if canonical:
            if canonical.get('evaluation_eligible') is not True or canonical.get('status')!='closed':
                raise ValueError('clean_closed_cash_required')
            evidence=inspect(canonical,own['payload'])
            stage='EXECUTED_CANONICAL_CLOSED'
        elif own:stage='RESERVED_NO_CANONICAL_CLOSURE';evidence=None
        elif attempt:stage='ATTEMPTED_NO_RESERVATION';evidence=None
        else:stage='NO_ATTEMPT_LEDGER';evidence=None
        if not row['source_receipt_present']:diagnostic=dict(status='SOURCE_RECEIPT_NOT_IN_PINNED_PREFIX')
        elif row['public_price_conflicting_clocks']:diagnostic=dict(status='PUBLIC_PRICE_VARIANT_CONFLICT')
        else:
            proposal=dict(entry_reference=str(native['signal_reference']),risk_distance=str(native['risk_distance']),
                stop_price=str(native['stop_price']),target_price=str(native['target_price']),original_close_time=row['close_time'])
            try:diagnostic=path(proposal,row['public_bars'],row['side'])
            except ValueError as exc:
                if str(exc)!='future_price_path_gap':raise
                diagnostic=dict(status='PUBLIC_PREFIX_GAP_UNKNOWN_FIRST_CONTACT')
        attempt_payload=attempt['payload'] if attempt else {}
        reason=attempt_payload.get('reason') or attempt_payload.get('error_type') or attempt_payload.get('status')
        if reason:reason_counts[stage+':'+str(reason)]+=1
        measured.append(dict(candidate=cid,symbol=row['symbol'],side=row['side'],close_time=row['close_time'],
            selection_stage=stage,original_source_status=native['status'],original_route=native['route'],
            source_market_admission=row['source_market_admission'],attempt_status=attempt_payload.get('status'),
            attempt_reason=reason,owner_state=own['state'] if own else None,
            canonical_outcome=canonical['outcome'] if canonical else None,actual_cash=evidence,
            source_price_diagnostic=diagnostic))
    groups=defaultdict(list)
    for row in measured:
        for key in ('ALL',row['side'],row['selection_stage'],row['side']+':'+row['selection_stage']):groups[key].append(row)
    summaries={k:dict(count=len(v),source_path_statuses=dict(Counter(r['source_price_diagnostic']['status'] for r in v)),
        actual_closed_count=sum(r['actual_cash'] is not None for r in v),
        actual_outcomes=dict(Counter(r['canonical_outcome'] for r in v if r['canonical_outcome'])),
        actual_closed_net=str(sum((D(r['actual_cash']['net']) for r in v if r['actual_cash']),D(0)))) for k,v in sorted(groups.items())}
    return dict(rows=measured,groups=summaries,attempt_reasons=dict(reason_counts),
        whole_native_entry_population_at_selected_clocks=True,full_outcome_independent_birth_cohort=False,
        economic_cure=False,source_price_diagnostic_is_actual_execution=False,management_fees_funding_capacity_simulated=False,
        actual_execution_economics_separate_from_public_path_labels=True,financial_writes=0,exchange_requests=0,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();raw=args.source.read_bytes();out=analyze(json.loads(raw))
    out['source_sha256']=hashlib.sha256(raw).hexdigest();out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
