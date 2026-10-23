"""Read-only exact causal feature/payoff join, never a candidate selector."""
import argparse
from collections import defaultdict, Counter
from decimal import Decimal as D
from datetime import datetime, timezone
import json
from pathlib import Path
from tools.analyze_successor_historical_price_layer import sha

FLOW_SHA='3e269fc086d381b531876ec231ad27379630f88dec2110704de112dc8e5c1eba'
TAIL_SHA='3f55a0f37cb438040d6ddb57cf9dc90798499d548bd6ca5f9052a2f08990b879'
MATCH=('symbol','side','decision_time','signal_close_time','route','reference','stop','target','paths','frozen_level')


def identity(row):return tuple(row[k] for k in MATCH[:4])


def sign(value):
    if value is None:return 'UNDEFINED'
    value=D(value)
    if not value.is_finite() or not -1<=value<=1:raise ValueError('flow_balance_invalid')
    return 'POSITIVE' if value>0 else 'NEGATIVE' if value<0 else 'ZERO'


def join(flow,tail):
    first=[r for r in flow if r['first_eligible_per_hour_side'] is True]
    mapped={identity(r):r for r in first}
    if len(mapped)!=len(first) or len(mapped)!=6401 or len(tail)!=6401:raise ValueError('full_population_required')
    seen=set();result=[]
    for row in tail:
        key=identity(row)
        if key in seen:raise ValueError('duplicate_tail_identity')
        seen.add(key);original=mapped.get(key)
        if original is None or any(original[k]!=row[k] for k in MATCH):raise ValueError('original_geometry_conflict')
        result.append(dict(row,flow_features=original['features']))
    if seen!=set(mapped):raise ValueError('identity_coverage')
    return result


def summarize(rows):
    paired=[r for r in rows if r['capped']['r'] is not None and r['uncapped']['r'] is not None]
    out=dict(denominator=len(rows),common_known=len(paired),
             capped_states=dict(Counter(r['capped']['state'] for r in rows)),
             uncapped_states=dict(Counter(r['uncapped']['state'] for r in rows)))
    for policy in ('capped','uncapped'):
        rs=[D(r[policy]['r']) for r in paired]
        fractions=[D(r[policy]['r'])*abs(D(str(r['reference']))-D(str(r['stop'])))/D(str(r['reference'])) for r in paired]
        total=sum(fractions,D(0));top=sum(sorted(fractions,reverse=True)[:10],D(0))
        out[policy]=dict(ideal_sum_r=str(sum(rs,D(0))),gross_fraction_sum=str(total),
            mean_gross_basis_points=str(total/len(paired)*10000) if paired else None,
            gross_fraction_without_top10=str(total-top),positive_count=sum(v>0 for v in fractions))
    return out


def analyze(rows):
    groups=defaultdict(list)
    for row in rows:
        month=datetime.fromtimestamp(row['signal_close_time']/1000,timezone.utc).strftime('%Y-%m')
        for unit in ('base','quote'):
            f=row['flow_features'];pair=(sign(f['previous12_'+unit+'_balance']),sign(f['signal_'+unit+'_balance']))
            for scope,label in (('overall','ALL'),('month',month)):
                groups[(scope,label,row['side'],unit,*pair)].append(row)
    return [dict(scope=k[0],label=k[1],side=k[2],unit=k[3],previous_sign=k[4],signal_sign=k[5],**summarize(v)) for k,v in sorted(groups.items())]


def main():
    p=argparse.ArgumentParser()
    for name in ('flow','tail','contract','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if sha(a.flow)!=FLOW_SHA or sha(a.tail)!=TAIL_SHA:raise ValueError('pinned_artifacts_required')
    flow=json.loads(a.flow.read_bytes());tail=json.loads(a.tail.read_bytes())
    if flow['native_manifest_sha256']!=tail['baseline_manifest_sha256']:raise ValueError('baseline_manifest_conflict')
    rows=join(flow['rows'],tail['rows']);groups=analyze(rows)
    result=dict(groups=groups,first_count=len(rows),flow_sha256=FLOW_SHA,tail_sha256=TAIL_SHA,
        contract_sha256=sha(a.contract),implementation_sha256=sha(Path(__file__)),
        threshold_search=False,portfolio_simulated=False,economic_validation=False,policy_promoted=False,
        authenticated_flow_receipts=False,untouched_holdout=False,exchange_requests=0,financial_writes=0)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(sha256=sha(a.output),groups=[g for g in groups if g['scope']=='overall' and g['unit']=='base'])))


if __name__=='__main__':main()
