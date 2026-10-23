"""Recompute original quote age without simulating rejected trades or PnL."""
from collections import Counter
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path


def analyze(capture,snapshot):
    trades={r['successor_candidate_id']:r for r in snapshot['new_rows']}
    rows=capture['rows']
    if (len(trades)!=len(snapshot['new_rows']) or len(rows)!=len(trades)
            or len({r['candidate'] for r in rows})!=len(rows)
            or set(trades)!=set(r['candidate'] for r in rows)):
        raise ValueError('complete_unique_cohort_required')
    if any(capture.get(k)!=0 for k in ('exchange_requests','runtime_changes','financial_writes')):
        raise ValueError('cold_capture_required')
    known=[];unknown=[]
    for row in rows:
        trade=trades[row['candidate']];owner=snapshot['new_owners'][row['candidate']]
        if (any(row[k]!=trade[k] for k in ('symbol','side','outcome'))
                or Decimal(row['net_pnl_usdt'])!=Decimal(str(trade['net_pnl_usdt']))
                or row['binding_prepared_at_ms']!=owner['binding']['prepared_at_ms']
                or row['claim_started_at_ms']!=owner['submitted_at_ms']):
            raise ValueError('original_owner_and_trade_identity')
        prepared,claimed=row['binding_prepared_at_ms'],row['claim_started_at_ms']
        if type(prepared)is not int or type(claimed)is not int or claimed<prepared:
            raise ValueError('invalid_owner_clocks')
        if row['binding_age_at_claim_ms']!=claimed-prepared:
            raise ValueError('binding_age_equation')
        if row['transport']=='DEMO_WEBSOCKET':
            observed=row['quote_observed_at_ms'];age=row['quote_age_at_prepare_ms']
            if (type(observed)is not int or type(age)is not int or not 0<=age<=2000
                    or observed+age!=prepared or row['price_age_at_claim_ms']!=claimed-observed
                    or row['quote_clock_quality']!='EXCHANGE_CLOCK_RECORDED'):
                raise ValueError('original_exchange_quote_clock_equation')
            known.append(row)
        else:
            if (row['quote_clock_quality']!='UNKNOWN_LEGACY_REST_OR_MISSING'
                    or row['price_age_at_claim_ms'] is not None):
                raise ValueError('unknown_price_clock_must_remain_unknown')
            unknown.append(row)
    violations=[r for r in known if r['price_age_at_claim_ms']>2000]
    return dict(count=len(rows),known_exchange_clocks=len(known),unknown_clocks=len(unknown),
        original_quote_age_over2000_at_claim=len(violations),
        violations_by_outcome=dict(Counter(r['outcome'] for r in violations)),
        maximum_recorded_age_ms=max((r['price_age_at_claim_ms'] for r in known),default=None),
        maximum_binding_age_ms=max((r['binding_age_at_claim_ms'] for r in known),default=None),
        all_original_clock_equations_verified=True,actual_post_clock_verified=False,
        economic_cause_established=False,counterfactual_trade_pnl='NOT_COMPUTED',
        exchange_requests=0,runtime_changes=0,financial_writes=0)


def main():
    pack=Path('data_lake/research/successor_claim_quote_age_20261017_v1')
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture',type=Path,default=pack/'capture.json')
    parser.add_argument('--snapshot',type=Path,default=Path('data_lake/research/successor_funding_loss_join_20261017_v1/closures_snapshot.json'))
    parser.add_argument('--output',type=Path,default=pack/'analysis_v1.json')
    args=parser.parse_args()
    raw=args.capture.read_bytes();snapshot_raw=args.snapshot.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='4f170e0ba6a6364bb4b4c2750e7285b9f7569a9b0297d313a0666977a229b4e7':
        raise ValueError('frozen_capture_required')
    if hashlib.sha256(snapshot_raw).hexdigest()!='d33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f':
        raise ValueError('frozen_snapshot_required')
    result=analyze(json.loads(raw),json.loads(snapshot_raw))
    result['input_sha256']=dict(capture=hashlib.sha256(raw).hexdigest(),snapshot=hashlib.sha256(snapshot_raw).hexdigest())
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()
