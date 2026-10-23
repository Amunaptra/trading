"""Endpoint-second Public trade-price bounds, unknown endpoints retained."""
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_same_clock_public import gross_bounds
from tools.collect_successor_same_second_public import validate

BASE=Path(__file__).resolve().parents[1]


def analyze(seconds,minutes,snapshot,cohort):
    if seconds['state']!='COMPLETE' or len(seconds['rows'])!=seconds['expected_endpoints']:
        raise ValueError('endpoint_collection_incomplete')
    endpoints={(r['symbol'],r['second_ms']):r for r in seconds['rows']}
    if len(endpoints)!=len(seconds['rows']):
        raise ValueError('duplicate_endpoint')
    minute_rows={r['candidate']:r for r in minutes['rows']};rows=[]
    for r in cohort['rows']:
        cid=r['candidate'];o=snapshot['new_owners'][cid]
        orders=[o['entry_order'],*o['exit_progress']['exit_orders']]
        endpoint_bars=[];unknown=[]
        minute_prices={b[0]:b for b in minute_rows[cid]['bars']}
        for order in orders:
            second=int(order['updateTime'])//1000*1000
            endpoint=endpoints.get((r['symbol'],second))
            if endpoint is None:
                raise ValueError('missing_declared_endpoint')
            quality=validate(endpoint['trades'],second)
            if quality!=endpoint['quality']:
                raise ValueError('endpoint_quality_drift')
            if quality!='OBSERVED_NON_SATURATED':
                unknown.append(dict(second_ms=second,quality=quality));endpoint_bars.append(None);continue
            trades=endpoint['trades'];prices=[D(t['p']) for t in trades]
            minute=minute_prices[second//60000*60000]
            if min(prices)<D(minute[3]) or max(prices)>D(minute[2]):
                raise ValueError('aggregate_price_outside_retained_minute')
            endpoint_bars.append([second,trades[0]['p'],str(max(prices)),str(min(prices)),trades[-1]['p']])
        row=dict(candidate=cid,symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
                 actual_demo_gross=r['gross'],actual_demo_fee=r['commission'],actual_demo_net=r['net'],
                 endpoint_unknown=unknown,public_gross_lower=None,public_gross_upper=None)
        if unknown:
            row['quality']='UNKNOWN_ENDPOINT_PRICE'
        else:
            lower,upper=gross_bounds(r['side'],r['qty'],endpoint_bars[0],
                [(e['executedQty'],b) for e,b in zip(orders[1:],endpoint_bars[1:])])
            actual=D(r['gross']);fee=D(r['commission'])
            row.update(quality='OBSERVED_PRICE_BOUNDS',public_gross_lower=str(lower),public_gross_upper=str(upper),
                same_demo_fee_lower_NOT_PUBLIC_PNL=str(lower-fee),same_demo_fee_upper_NOT_PUBLIC_PNL=str(upper-fee),
                range_position='BELOW_PUBLIC_SECOND_RANGE' if actual<lower else 'ABOVE_PUBLIC_SECOND_RANGE' if actual>upper else 'WITHIN_PUBLIC_SECOND_RANGE')
        rows.append(row)
    if len(rows)!=28 or len({r['candidate'] for r in rows})!=28:
        raise ValueError('whole28_required')
    groups={}
    for label in ('ALL','long','short','stop','profit_lock','tp1'):
        selected=[r for r in rows if label=='ALL' or r['side']==label or r['outcome']==label]
        known=[r for r in selected if r['quality']=='OBSERVED_PRICE_BOUNDS']
        groups[label]=dict(total=len(selected),known=len(known),unknown=len(selected)-len(known),
            range_positions=dict(Counter(r['range_position'] for r in known)),
            known_actual_demo_gross=str(sum((D(r['actual_demo_gross']) for r in known),D(0))),
            known_actual_demo_fee=str(sum((D(r['actual_demo_fee']) for r in known),D(0))),
            known_public_lower_sum=str(sum((D(r['public_gross_lower']) for r in known),D(0))),
            known_public_upper_sum=str(sum((D(r['public_gross_upper']) for r in known),D(0))))
    return dict(rows=rows,groups=groups,count=28,endpoint_quality_counts=dict(Counter(r['quality'] for r in seconds['rows'])),
                complete_cohort_cash_bounds=False if any(r['quality']!='OBSERVED_PRICE_BOUNDS' for r in rows) else True,
                public_fill_or_book_simulated=False,exact_clock_synchronization_verified=False,
                economic_qualification=False,runtime_changes=0,financial_writes=0)


def main():
    root=BASE/'data_lake/research/successor_same_clock_public_20261016_local'
    paths=dict(seconds=root/'seconds_observations_v1.json',minutes=root/'observations_v1.json',
        snapshot=BASE/'research_lab/reports/successor_current_loss_delta_20261016T1350_v1.json',
        cohort=BASE/'research_lab/reports/successor_fresh_closure_attribution_20261016T1350_v2.json')
    raw={k:p.read_bytes() for k,p in paths.items()};data={k:json.loads(v) for k,v in raw.items()}
    sha=lambda b:hashlib.sha256(b).hexdigest()
    for k in ('snapshot','cohort'):
        if data['seconds']['input_sha256'][k]!=sha(raw[k]) or data['minutes']['input_sha256'][k]!=sha(raw[k]):
            raise ValueError('cohort_pins')
    result=analyze(data['seconds'],data['minutes'],data['snapshot'],data['cohort'])
    result['input_sha256']={k:sha(v) for k,v in raw.items()};result['implementation_sha256']=sha(Path(__file__).read_bytes())
    result['protocol_sha256']=data['seconds']['input_sha256']['protocol']
    if sha((BASE/'docs/arch/cpc_successor_v1/PublicDemoSecondClockDiagnosticV1.md').read_bytes())!=result['protocol_sha256']:
        raise ValueError('protocol_drift')
    with (BASE/'research_lab/reports/successor_public_demo_same_second_20261016_v1.json').open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(groups=result['groups'],endpoint_quality_counts=result['endpoint_quality_counts'])))


if __name__=='__main__':
    main()
