"""Cold accounting partition: what the clock repair does NOT establish."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path

from tools.analyze_successor_claim_quote_age_20261017 import analyze as validate_clocks

PINS = {
    'capture': '4f170e0ba6a6364bb4b4c2750e7285b9f7569a9b0297d313a0666977a229b4e7',
    'snapshot': 'd33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f',
}


def amount(value):
    if isinstance(value, bool):
        raise ValueError('boolean_cash')
    number = Decimal(str(value))
    if not number.is_finite():
        raise ValueError('nonfinite_cash')
    return number


def partition(capture, snapshot):
    validate_clocks(capture, snapshot)
    trades = {r['successor_candidate_id']: r for r in snapshot['new_rows']}
    groups = {}
    for clock in capture['rows']:
        row = trades[clock['candidate']]
        age = clock['price_age_at_claim_ms']
        group = ('UNKNOWN_LEGACY_CLOCK' if age is None else
                 'OVER_EXISTING_LIFETIME_AT_CLAIM' if age > 2000 else
                 'WITHIN_EXISTING_LIFETIME_AT_CLAIM')
        net, gross, fee = (amount(row[k]) for k in
                           ('net_pnl_usdt', 'realized_pnl_usdt', 'commission_usdt'))
        if gross-fee != net or fee < 0:
            raise ValueError('canonical_cash_identity')
        record = dict(candidate=clock['candidate'], symbol=row['symbol'], side=row['side'],
                      outcome=row['outcome'], net=net, gross=gross, fee=fee)
        groups.setdefault(group, []).append(record)

    def summary(rows):
        return dict(count=len(rows), outcomes=dict(Counter(r['outcome'] for r in rows)),
                    gross=str(sum((r['gross'] for r in rows), Decimal(0))),
                    commission=str(sum((r['fee'] for r in rows), Decimal(0))),
                    net_excluding_funding=str(sum((r['net'] for r in rows), Decimal(0))))

    out = {}
    for group, rows in groups.items():
        out[group] = dict(summary(rows), sides={side: summary([r for r in rows if r['side']==side])
                                               for side in ('long', 'short')},
                          candidate_ids=sorted(r['candidate'] for r in rows))
    all_rows = [row for rows in groups.values() for row in rows]
    return dict(schema_version='SuccessorClockLossBoundaryV1', full=summary(all_rows), groups=out,
                partition_is_observational=True, actual_post_age='NOT_ARCHIVED',
                pure_software_causation='NOT_ESTABLISHED',
                hypothetical_gate_pnl='NOT_COMPUTED', forward_repair_effect='NOT_ESTIMATED',
                source_qualification='NOT_ESTABLISHED_BY_CLOCK_REPAIR',
                exchange_requests=0, runtime_changes=0, financial_writes=0)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args()
    inputs={}
    for name in PINS:
        raw=getattr(args, name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=PINS[name]:
            raise ValueError('frozen_input_required:'+name)
        inputs[name]=json.loads(raw)
    result=partition(**inputs)
    result['input_sha256']=PINS
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='groups'}, sort_keys=True))


if __name__=='__main__':
    main()
