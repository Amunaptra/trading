"""Unchanged breadth recipe, receipt-causal and leave-one-symbol-out.

Prior/current bars can be known at source; the next bar is explicitly POSTHOC.
No future-bar label may be promoted into an original-entry feature.
"""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_short_cluster import breadth


def direction(value,side):
    if value is None:return 'UNKNOWN'
    signed=D(value)*(1 if side=='long' else -1)
    return 'ALIGNED' if signed>0 else 'OPPOSED' if signed<0 else 'FLAT'


def market_at(by_clock,clock,*,symbol,cutoff,expected):
    visible={}
    for r in by_clock.get(clock,[]):
        if r['symbol']==symbol:continue
        if cutoff is not None and (r['received_at_ms']>cutoff or r['recorded_at_ms']>cutoff):continue
        signature=tuple(str(r[k]) for k in ('open','high','low','close'))
        if r['symbol'] in visible:
            old=visible[r['symbol']]
            if tuple(str(old[k]) for k in ('open','high','low','close'))!=signature:raise ValueError('visible_price_conflict')
            if max(r['received_at_ms'],r['recorded_at_ms'])>=max(old['received_at_ms'],old['recorded_at_ms']):continue
        visible[r['symbol']]=r
    values=[dict(receipt={**r,**{k:str(r[k]) for k in ('open','high','low','close')}}) for r in visible.values()]
    out=breadth(values,cutoff)
    out.update(expected_symbols=expected-1,complete_universe=len(visible)==expected-1,
        excluded_source_symbol=symbol,recorded_and_received_before_cutoff=cutoff is not None)
    return out


def analyze(cohort,capture,paths):
    expected=set(cohort['symbols']);by_clock=defaultdict(list)
    if set(capture['expected_symbols'])!=expected or len(expected)!=len(cohort['symbols']):raise ValueError('universe_identity')
    for r in capture['rows']:
        if (r['symbol'] not in expected or r['close_time']-r['open_time']!=299999
                or not r['close_time']<r['received_at_ms']<=r['recorded_at_ms']):raise ValueError('causal_receipt_clock')
        by_clock[r['close_time']].append(r)
    actual={r['candidate']:r for r in paths['rows']}
    if len(actual)!=len(paths['rows']) or set(actual)!={r['candidate'] for r in cohort['rows']}:raise ValueError('whole_candidate_denominator')
    rows=[]
    for r in cohort['rows']:
        clock=r['close_time'];at=r['native']['as_of_ms'];symbol=r['symbol'];side=r['side']
        if not clock<at<clock+15000:raise ValueError('source_cutoff_not_original_window')
        prior=market_at(by_clock,clock-300000,symbol=symbol,cutoff=at,expected=len(expected))
        current=market_at(by_clock,clock,symbol=symbol,cutoff=at,expected=len(expected))
        after=market_at(by_clock,clock+300000,symbol=symbol,cutoff=None,expected=len(expected))
        original=actual[r['candidate']];cash=original.get('actual_cash')
        rows.append(dict(candidate=r['candidate'],symbol=symbol,side=side,close_time=clock,source_asof_ms=at,
            prior_closed_bar_market=prior,source_bar_visible_market=current,first_next_bar_market_POSTHOC=after,
            prior_alignment=direction(prior['median_bar_return_bp'],side),
            source_visible_alignment=direction(current['median_bar_return_bp'],side),
            next_alignment_POSTHOC=direction(after['median_bar_return_bp'],side),
            original_selection_stage=original['selection_stage'],public_price_diagnostic=original['source_price_diagnostic'],
            actual_closed_net=cash['net'] if cash else None,actual_outcome=original['canonical_outcome']))
    groups=defaultdict(list)
    for r in rows:
        transition=r['prior_alignment']+'->'+r['next_alignment_POSTHOC']
        for k in ('ALL',r['side'],'prior:'+r['prior_alignment'],'next_POSTHOC:'+r['next_alignment_POSTHOC'],
                  'transition_POSTHOC:'+transition,r['side']+':prior:'+r['prior_alignment'],
                  r['side']+':next_POSTHOC:'+r['next_alignment_POSTHOC']):groups[k].append(r)
    summary={k:dict(count=len(v),source_clocks=len({r['close_time'] for r in v}),
        public_path_statuses=dict(Counter(r['public_price_diagnostic']['status'] for r in v)),
        actual_closed_count=sum(r['actual_closed_net'] is not None for r in v),
        actual_outcomes=dict(Counter(r['actual_outcome'] for r in v if r['actual_outcome'])),
        actual_closed_net=str(sum((D(r['actual_closed_net']) for r in v if r['actual_closed_net'] is not None),D(0)))) for k,v in sorted(groups.items())}
    return dict(rows=rows,groups=summary,financial_writes=0,exchange_requests=0,runtime_authority='NONE',
        threshold_fit=False,market_regime_gate_installed=False,economic_cure=False,
        next_bar_is_not_known_at_entry=True,actual_native_consumed_breadth=False,
        leave_source_symbol_out=True,clock_selection_outcome_independent=False)


def main():
    p=argparse.ArgumentParser()
    for k in ('cohort','capture','paths','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('cohort','capture','paths')}
    data={k:json.loads(v) for k,v in raw.items()}
    if hashlib.sha256(raw['cohort']).hexdigest()!=data['capture']['cohort_sha256']:raise ValueError('cohort_pin')
    out=analyze(data['cohort'],data['capture'],data['paths']);out['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out['breadth_implementation_sha256']=hashlib.sha256(Path(breadth.__code__.co_filename).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
