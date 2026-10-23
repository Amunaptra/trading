"""Conservative price-range comparison at actual Demo clocks, never a replay."""
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.collect_successor_same_clock_public import validate

BASE=Path(__file__).resolve().parents[1]


def gross_bounds(side,quantity,entry_bar,exit_bars):
    qty=D(str(quantity));low_entry=D(str(entry_bar[3]));high_entry=D(str(entry_bar[2]))
    if side not in ('long','short') or qty<=0 or sum((D(str(q)) for q,b in exit_bars),D(0))!=qty:
        raise ValueError('side_quantity_conservation')
    low_exit=sum((D(str(q))*D(str(b[3])) for q,b in exit_bars),D(0))
    high_exit=sum((D(str(q))*D(str(b[2])) for q,b in exit_bars),D(0))
    return (low_exit-qty*high_entry,high_exit-qty*low_entry) if side=='long' else (qty*low_entry-high_exit,qty*high_entry-low_exit)


def analyze(observations,snapshot,cohort):
    if observations['state']!='COMPLETE' or len(observations['rows'])!=28:
        raise ValueError('whole28_observation_completion')
    captured={r['candidate']:r for r in observations['rows']}
    if len(captured)!=28 or set(captured)!={r['candidate'] for r in cohort['rows']}:
        raise ValueError('exact28_population')
    result=[]
    for r in cohort['rows']:
        cid=r['candidate'];o=snapshot['new_owners'][cid];price=captured[cid]
        if not price['ok'] or price['symbol']!=r['symbol']:
            raise ValueError('price_identity')
        entry_time=int(o['entry_order']['updateTime']);exits=o['exit_progress']['exit_orders']
        end_time=max(int(e['updateTime']) for e in exits)
        start=entry_time//60000*60000;end=(end_time//60000+1)*60000-1
        if (start,end)!=(price['start_ms'],price['end_ms']):
            raise ValueError('actual_clock_window')
        bars=validate(price['bars'],start,end);by_time={b[0]:b for b in bars}
        entry_bar=by_time[start]
        exit_bars=[(e['executedQty'],by_time[int(e['updateTime'])//60000*60000]) for e in exits]
        lower,upper=gross_bounds(r['side'],r['qty'],entry_bar,exit_bars)
        actual=D(r['gross']);fee=D(r['commission'])
        position='BELOW_PUBLIC_OUTER_RANGE' if actual<lower else 'ABOVE_PUBLIC_OUTER_RANGE' if actual>upper else 'WITHIN_PUBLIC_OUTER_RANGE'
        # Whole-minute range deliberately overincludes time outside ownership.
        stop=D(r['stop'])
        touch=any(D(b[3])<=stop for b in bars) if r['side']=='long' else any(D(b[2])>=stop for b in bars)
        result.append(dict(candidate=cid,symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
                           entry_ms=entry_time,last_exit_ms=end_time,quantity=r['qty'],
                           actual_demo_gross=str(actual),actual_demo_fee=str(fee),actual_demo_net=r['net'],
                           public_gross_outer_lower=str(lower),public_gross_outer_upper=str(upper),
                           same_demo_fee_lower_NOT_PUBLIC_PNL=str(lower-fee),
                           same_demo_fee_upper_NOT_PUBLIC_PNL=str(upper-fee),range_position=position,
                           public_trade_bar_touches_original_stop_in_overinclusive_window=touch,
                           public_mark_trigger_or_intraminute_sequence_verified=False))
    groups={}
    for label in ['ALL','long','short','stop','profit_lock','tp1']:
        selected=[r for r in result if label=='ALL' or r['side']==label or r['outcome']==label]
        groups[label]=dict(n=len(selected),range_positions=dict(Counter(r['range_position'] for r in selected)),
                           actual_demo_gross=str(sum((D(r['actual_demo_gross']) for r in selected),D(0))),
                           public_outer_lower_sum=str(sum((D(r['public_gross_outer_lower']) for r in selected),D(0))),
                           public_outer_upper_sum=str(sum((D(r['public_gross_outer_upper']) for r in selected),D(0))),
                           stop_touch_bar_count=sum(r['public_trade_bar_touches_original_stop_in_overinclusive_window'] for r in selected))
    return dict(rows=result,groups=groups,count=28,public_tick_or_fill_verified=False,
                public_mark_path_measured=False,feasible_counterfactual_strategy=False,
                funding_included=False,economic_qualification=False,runtime_changes=0,financial_writes=0)


def main():
    paths=dict(observations=BASE/'data_lake/research/successor_same_clock_public_20261016_local/observations_v1.json',
               snapshot=BASE/'research_lab/reports/successor_current_loss_delta_20261016T1350_v1.json',
               cohort=BASE/'research_lab/reports/successor_fresh_closure_attribution_20261016T1350_v2.json')
    raw={k:p.read_bytes() for k,p in paths.items()};data={k:json.loads(v) for k,v in raw.items()}
    sha=lambda b:hashlib.sha256(b).hexdigest()
    if any(data['observations']['input_sha256'][k]!=sha(raw[k]) for k in ('snapshot','cohort')):
        raise ValueError('observation_parent_pins')
    protocol=BASE/'docs/arch/cpc_successor_v1/PublicDemoSameClockDiagnosticV1.md'
    if data['observations']['input_sha256']['protocol']!=sha(protocol.read_bytes()):
        raise ValueError('sealed_protocol')
    result=analyze(data['observations'],data['snapshot'],data['cohort'])
    result['input_sha256']={k:sha(v) for k,v in raw.items()};result['protocol_sha256']=sha(protocol.read_bytes())
    result['implementation_sha256']=sha(Path(__file__).read_bytes())
    output=BASE/'research_lab/reports/successor_public_demo_same_clock_20261016_v1.json'
    with output.open('x',encoding='utf-8') as out:
        json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(result['groups']))


if __name__=='__main__':
    main()
