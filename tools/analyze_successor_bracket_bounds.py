"""Fixed-source bracket trigger arithmetic; NOT executable portfolio bounds.

Unknown/ambiguous paths get BOTH alternatives, never silently counted losses.
No fill/slippage/fees/funding/profit-lock/capacity model is implied.
"""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib,json
from pathlib import Path


def bounds(native,side,status):
    sign=D(1 if side=='long' else -1)
    if side not in ('long','short'):raise ValueError('side')
    entry,stop,target=(D(str(native[k])) for k in ('signal_reference','stop_price','target_price'))
    if not all(x.is_finite() and x>0 for x in (entry,stop,target)):raise ValueError('positive_finite_geometry')
    risk=sign*(entry-stop);reward=sign*(target-entry)
    if risk<=0 or reward<=0:raise ValueError('directional_geometry')
    target_r=reward/risk
    if status=='PUBLIC_STOP_LEVEL_FIRST':low=high=-D(1)
    elif status=='PUBLIC_TARGET_LEVEL_FIRST':low=high=target_r
    else:low,high=-D(1),target_r
    return dict(lower_trigger_r=str(low),upper_trigger_r=str(high),target_r=str(target_r),
        lower_100_notional_quote_arithmetic=str(D(100)*risk/entry*low),
        upper_100_notional_quote_arithmetic=str(D(100)*risk/entry*high),
        unknown_path_retained=status not in ('PUBLIC_STOP_LEVEL_FIRST','PUBLIC_TARGET_LEVEL_FIRST'))


def analyze(cohort,paths):
    originals={r['candidate']:r for r in cohort['rows']}
    if len(originals)!=len(cohort['rows']) or len({r['candidate'] for r in paths['rows']})!=len(paths['rows']):
        raise ValueError('duplicate_candidate')
    if set(originals)!={r['candidate'] for r in paths['rows']}:raise ValueError('whole_native_population')
    rows=[]
    for row in paths['rows']:
        source=originals[row['candidate']]
        if (row['symbol'],row['side'],row['close_time'])!=(source['symbol'],source['side'],source['close_time']):
            raise ValueError('original_source_identity')
        status=row['source_price_diagnostic']['status']
        rows.append(dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],path_status=status,
            **bounds(source['native'],source['side'],status)))
    fields=('lower_trigger_r','upper_trigger_r','lower_100_notional_quote_arithmetic','upper_100_notional_quote_arithmetic')
    return dict(rows=rows,source_event_count=len(rows),path_statuses=dict(Counter(r['path_status'] for r in rows)),
        component_arithmetic_sums={k:str(sum((D(r[k]) for r in rows),D(0))) for k in fields},
        ideal_trigger_prices_only=True,source_events_overlap=True,executable_portfolio_bounds=False,
        stop_gap_or_fill_loss_bounded=False,actual_profit_lock_simulated=False,
        fees_funding_capacity_quantity_rounding_simulated=False,notional100_is_not_an_allocation=True,
        statistical_holdout=False,economic_cure=False,financial_writes=0,exchange_requests=0,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for key in ('cohort','paths','output'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('cohort','paths')}
    paths=json.loads(raw['paths'])
    if hashlib.sha256(raw['cohort']).hexdigest()!=paths['source_sha256']:raise ValueError('original_path_input_hash')
    out=analyze(json.loads(raw['cohort']),paths)
    out['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
