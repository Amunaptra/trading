"""Can the existing 1.2R lock affect an original stop? Conservative mark bounds."""
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path


def measure(row):
    if row.get('ok') is not True or row.get('complete_grid') is not True:
        raise ValueError('mark_grid_incomplete')
    bars=row['bars']
    if len(bars)!=row['expected_bars'] or not bars:raise ValueError('mark_grid_count_mismatch')
    step=row['interval_ms']
    for i,b in enumerate(bars):
        if b['close_time']!=b['open_time']+step-1 or (i and b['open_time']!=bars[i-1]['open_time']+step):
            raise ValueError('mark_grid_discontinuity')
        o,h,l,c=(D(b[k]) for k in ('open','high','low','close'))
        if not all(x.is_finite() and x>0 for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:
            raise ValueError('mark_ohlc_invalid')
    entry,stop=D(row['actual_entry']),D(row['original_stop'])
    if row['side'] not in ('long','short'):raise ValueError('side_invalid')
    sign=D(1 if row['side']=='long' else -1);risk=sign*(entry-stop)
    if risk<=0:raise ValueError('risk_invalid')
    if not bars[0]['open_time']<=row['entry_ms']<=row['exit_ms']<=bars[-1]['close_time']:
        raise ValueError('trade_not_covered')
    favorable='high' if sign>0 else 'low'
    overlap=[b for b in bars if b['open_time']<=row['exit_ms'] and b['close_time']>=row['entry_ms']]
    interior=[b for b in overlap if b['open_time']>=row['entry_ms'] and b['close_time']<=row['exit_ms']]
    upper=max(sign*(D(b[favorable])-entry)/risk for b in overlap)
    observed=max((sign*(D(b[favorable])-entry)/risk for b in interior),default=None)
    threshold=D('1.2') # Unchanged existing native hard-R first activation, not fitted.
    state='DEFINITELY_UNREACHABLE_BEFORE_ACTUAL_EXIT' if upper<threshold else (
        'REACHED_IN_FULLY_IN_TRADE_MARK_BAR' if observed is not None and observed>=threshold else
        'PARTIAL_ENTRY_EXIT_BAR_AMBIGUOUS')
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        upper_r=str(upper),interior_r=str(observed) if observed is not None else None,state=state)


def main():
    root=Path('/srv/ai-server/trading');path=root/'research_lab/reports/successor_demo_mark_paths_20261009T230159Z.json'
    raw=path.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cold_bound')
    source=json.loads(raw);rows=[];unknown=[]
    for r in source['rows']:
        try:rows.append(measure(r))
        except (ValueError,KeyError) as exc:unknown.append(dict(candidate=r['candidate'],reason=str(exc)))
    report=dict(rows=rows,unavailable=unknown,source_sha256=hashlib.sha256(raw).hexdigest(),
        groups={outcome:dict(Counter(r['state'] for r in rows if r['outcome']==outcome)) for outcome in ('stop','profit_lock','tp1')},
        scope='ACTUAL_EXIT_WINDOW_MARK_PRICE_BOUNDS_NOT_COUNTERFACTUAL_RETURNS',
        threshold_origin='UNCHANGED_NATIVE_HARD_R_1_2',financial_writes=0,exchange_requests=0,economic_validation=False)
    output=root/'research_lab/reports/successor_r_lock_reachability_20261010_v1.json'
    if output.exists():raise ValueError('new_output_required')
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'}))

if __name__=='__main__':main()
