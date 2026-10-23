"""All four-clock arms, attempts and cash; no hindsight rejection rule."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_latest_cash_execution import inspect
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity

def realized_payoff(rows):
    """Descriptive original exchange-stop R, not a fitted/predictive expectancy."""
    values=[]
    for row in rows:
        risk=D(row['exchange_trigger_risk'])
        if not risk.is_finite() or risk<=0:raise ValueError('original_exchange_stop_risk_invalid')
        values.append(D(row['net'])/risk)
    wins=[r for r in values if r>0];losses=[r for r in values if r<0]
    win=sum(wins,D(0))/len(wins) if wins else None
    loss=-sum(losses,D(0))/len(losses) if losses else None
    return dict(n=len(values),positive_net=len(wins),negative_net=len(losses),flat_net=len(values)-len(wins)-len(losses),
        mean_realized_net_r=str(sum(values,D(0))/len(values)) if values else None,
        mean_positive_net_r=str(win) if win is not None else None,
        mean_loss_magnitude_r=str(loss) if loss is not None else None,
        observed_positive_share=str(D(len(wins))/len(values)) if values else None,
        break_even_share_if_observed_magnitudes_repeated=str(loss/(win+loss)) if win is not None and loss is not None else None,
        risk_basis='FILLED_ENTRY_TO_ORIGINAL_EXCHANGE_SL_TRIGGER_TIMES_FILLED_QUANTITY',
        funding_included=False,predictive_expectancy_claimed=False,independent_sample_claimed=False)


def analyze(source):
    symbols=source['observed_receipt_symbols'];clocks=source['clocks']
    if source['selection_used_outcome'] or source['missing_patterns']:
        raise ValueError('whole_source_time_cohort_required')
    expected={(s,t) for s in symbols for t in clocks}
    pairs={(r['symbol'],r['close_time']) for r in source['patterns']}
    if len(pairs)!=len(source['patterns']) or pairs!=expected or source['expected_pairs']!=len(expected):
        raise ValueError('source_population_changed')
    arms={};status_counts=Counter();reasons=Counter()
    for p in source['patterns']:
        for side in ('long','short'):
            cid=candidate_identity(p['symbol'],side,p['close_time'])
            native=p['results'].get(side)
            status=native.get('status','NO_STATUS') if isinstance(native,dict) else 'SOURCE_UNAVAILABLE'
            status_counts[(side,status)]+=1
            for reason in (native.get('reason_codes',[]) if isinstance(native,dict) else p['results'].get('source',{}).get('reason_codes',[])):
                reasons[(side,status,reason)]+=1
            arms[cid]=dict(candidate=cid,symbol=p['symbol'],side=side,close_time=p['close_time'],
                native_status=status,native=native,source_pointer=p['pointer'],
                entry_policy_sha256=p['entry_policy_sha256'],membership_sha256=p['membership_sha256'])
    owners={r['candidate']:r for r in source['owners']};attempts={r['candidate']:r for r in source['attempts']}
    if len(owners)!=len(source['owners']) or len(attempts)!=len(source['attempts']) or not(set(owners)|set(attempts))<=set(arms):
        raise ValueError('journal_scope_identity')
    cash={}
    for r in source['canonical_cash']:
        cid=r['successor_candidate_id']
        if cid in cash:raise ValueError('duplicate_canonical_cash')
        cash[cid]=r
    if not set(cash)<=set(owners):raise ValueError('cash_missing_owner')
    rows=[];cash_rows=[]
    for cid in sorted(set(owners)|set(attempts)):
        arm=arms[cid];owner=owners.get(cid);attempt=attempts.get(cid)
        row={k:arm[k] for k in ('candidate','symbol','side','close_time','native_status')}
        row.update(owner_state=owner['state'] if owner else None,
            attempt_status=attempt['payload'].get('status') if attempt else None,
            attempt_reason=(attempt['payload'].get('reason') or 'NO_REASON_FIELD') if attempt else None,
            historical_absence_reason='UNKNOWN',cash_state='NO_OWNER' if not owner else 'NO_CANONICAL_CLOSURE_ASOF')
        if attempt:
            payload=attempt['payload']
            if (payload['candidate_id'],payload['symbol'],payload['finished_at_ms'])!=(cid,arm['symbol'],attempt['finished']):
                raise ValueError('attempt_identity')
            if payload['original_expires_at_ms']!=arm['close_time']+15000:raise ValueError('attempt_close_clock')
        if owner:
            payload=owner['payload'];plan=payload['intent']['successor_signal_plan'] if payload.get('intent') else payload['signal_plan']
            if (plan['candidate_id'],plan['symbol'],plan['side'],plan['close_time'])!=(cid,arm['symbol'],arm['side'],arm['close_time']):
                raise ValueError('owner_original_source_identity')
            if arm['native_status']!='ENTRY_WINDOW_OBSERVED':raise ValueError('owned_source_not_entry')
            if plan['entry_policy_sha256']!=arm['entry_policy_sha256'] or plan['membership_sha256']!=arm['membership_sha256']:
                raise ValueError('source_version_identity')
            native=arm['native']
            for field in ('stop_price','target_price','frozen_breakout_level'):
                if D(plan[field])!=D(str(native[field])):raise ValueError('original_fixed_geometry')
            row['recorded_fill_verified']=bool(payload.get('intent',{}).get('fill_verified'))
        if cid in cash:
            c=cash[cid]
            if c.get('status')!='closed' or c.get('evaluation_eligible') is not True:
                row['cash_state']='CLOSURE_NOT_ELIGIBLE';row['evaluation_reason']=c.get('evaluation_reason')
            else:
                facts=inspect(c,owner['payload']);cash_rows.append(facts)
                row.update(cash_state='EXACT_ELIGIBLE_CLOSURE',outcome=c['outcome'],net=c['net_pnl_usdt'])
        rows.append(row)
    states=Counter((r['side'],r['attempt_status'] or 'NONE',r['attempt_reason'] or 'NONE',r['owner_state'] or 'NONE',r['cash_state']) for r in rows)
    eligible_ids={cid for cid,a in arms.items() if a['native_status']=='ENTRY_WINDOW_OBSERVED'}
    return dict(captured_at=source['captured_at'],observed_symbols=len(symbols),source_clocks=clocks,
        exact_pattern_pairs=len(pairs),side_arms=len(arms),native_entry_observations=len(eligible_ids),
        native_status_counts=[dict(side=k[0],status=k[1],count=v) for k,v in sorted(status_counts.items())],
        native_reason_counts=[dict(side=k[0],status=k[1],reason=k[2],count=v) for k,v in sorted(reasons.items())],
        matched_attempts=len(attempts),matched_owners=len(owners),eligible_cash_closures=len(cash_rows),
        owners_without_canonical_eligible_closure=sum(r['owner_state'] is not None and r['cash_state']!='EXACT_ELIGIBLE_CLOSURE' for r in rows),
        native_entry_without_matched_attempt=len(eligible_ids-set(attempts)),
        missing_attempt_reason_inferred=False,source_time_selection_used_outcome=source.get('clock_selection_used_closure_outcome',False),
        within_clock_arm_selection_used_outcome=source.get('within_clock_arm_selection_used_outcome',False),
        rows=rows,cash_rows=cash_rows,
        groups=[dict(side=k[0],attempt_status=k[1],attempt_reason=k[2],owner_state=k[3],cash_state=k[4],count=v) for k,v in sorted(states.items())],
        cash_outcomes=dict(Counter(r['outcome'] for r in cash_rows)),
        exact_net=str(sum((D(r['net']) for r in cash_rows),D(0))),
        realized_payoff=realized_payoff(cash_rows),
        live_changes=0,financial_writes=0,request_count=0,economic_cure=False,
        source_market_selection_vs_unchosen_profitability_established=False)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    raw=a.source.read_bytes();r=analyze(json.loads(raw))
    r['source_sha256']=hashlib.sha256(raw).hexdigest();r['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(r,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in r.items() if k not in ('rows','cash_rows')}))


if __name__=='__main__':main()
