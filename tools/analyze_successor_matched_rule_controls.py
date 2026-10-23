"""Same-clock/side/context price-rule benchmark, not a trading replacement."""
import argparse
from collections import Counter,defaultdict
from decimal import Decimal as D
import gzip,hashlib,json
from pathlib import Path
from tools.analyze_successor_signal_price_paths import path
from tools.analyze_successor_bracket_bounds import bounds


def contiguous_end(row):
    clocks=[b['close_time'] for b in row['future_bars']]
    if len(set(clocks))!=len(clocks) or any(t<=row['close_time'] for t in clocks):raise ValueError('future_clock_identity')
    previous=row['close_time']
    for bar in sorted(row['future_bars'],key=lambda b:b['close_time']):
        if bar['close_time']-previous!=300000:break
        previous=bar['close_time']
    return previous


def analyze(source):
    grouped=defaultdict(list);seen=set()
    for row in source['rows']:
        key=(row['symbol'],row['side'],row['close_time'])
        if key in seen:raise ValueError('duplicate_arm')
        seen.add(key)
        if tuple(row['stratum'][:2])!=(row['close_time'],row['side']):raise ValueError('matching_identity')
        if row['source_selected'] and not row['positive_stop_geometry']:raise ValueError('native_nonpositive_geometry')
        grouped[tuple(row['stratum'])].append(row)
    if sum(r['source_selected'] for r in source['rows'])!=source['source_selected']:raise ValueError('whole_native_population')
    output=[];summaries=[]
    for key,members in sorted(grouped.items()):
        defined=[r for r in members if r['positive_stop_geometry']]
        native=[r for r in defined if r['source_selected']];controls=[r for r in defined if not r['source_selected']]
        if not native:raise ValueError('stratum_without_native')
        end=min(contiguous_end(r) for r in defined)
        measured=[]
        for r in defined:
            future=[b for b in r['future_bars'] if b['close_time']<=end]
            if any(t<=end for t in r['future_conflicting_clocks']):diagnostic=dict(status='PUBLIC_PRICE_VARIANT_CONFLICT')
            else:diagnostic=path(r['proposal'],future,r['side'])
            geometry={k:r['proposal'][v] for k,v in (('signal_reference','entry_reference'),('stop_price','stop_price'),('target_price','target_price'))}
            measured.append(dict(symbol=r['symbol'],side=r['side'],close_time=r['close_time'],stratum=r['stratum'],
                source_selected=r['source_selected'],original_status=r['original_status'],
                common_future_end=end,diagnostic=diagnostic,arithmetic=bounds(geometry,r['side'],diagnostic['status'])))
        output.extend(measured);n=[r for r in measured if r['source_selected']];c=[r for r in measured if not r['source_selected']]
        def summary(rows):
            return dict(count=len(rows),price_paths=dict(Counter(r['diagnostic']['status'] for r in rows)),
                lower_r=str(sum((D(r['arithmetic']['lower_trigger_r']) for r in rows),D(0))),
                upper_r=str(sum((D(r['arithmetic']['upper_trigger_r']) for r in rows),D(0))))
        ns,cs=summary(n),summary(c)
        if c:
            weight=D(len(n))/len(c);control_low=D(cs['lower_r'])*weight;control_high=D(cs['upper_r'])*weight
            lower=D(ns['lower_r'])-control_high;upper=D(ns['upper_r'])-control_low
            contrast=dict(source_minus_control_lower_r=str(lower),source_minus_control_upper_r=str(upper),
                same_native_slot_control_lower_r=str(control_low),same_native_slot_control_upper_r=str(control_high))
        else:contrast=None
        summaries.append(dict(stratum=list(key),native=ns,controls=cs,
            nonpositive_control_geometry=sum(not r['positive_stop_geometry'] for r in members),
            common_future_end=end,common_future_minutes=(end-key[0])//60000,
            comparable=bool(c),all_price_future_available=end>key[0],component_contrast=contrast))
    matched=[s for s in summaries if s['comparable']]
    fields=('source_minus_control_lower_r','source_minus_control_upper_r','same_native_slot_control_lower_r','same_native_slot_control_upper_r')
    contrasts={k:str(sum((D(s['component_contrast'][k]) for s in matched),D(0))) for k in fields}
    return dict(rows=output,strata=summaries,source_selected=source['source_selected'],
        matched_native=sum(s['native']['count'] for s in matched),component_contrasts=contrasts,
        native_paths=dict(Counter(r['diagnostic']['status'] for r in output if r['source_selected'])),
        control_paths=dict(Counter(r['diagnostic']['status'] for r in output if not r['source_selected'])),
        matched_nonpositive_controls=sum(s['nonpositive_control_geometry'] for s in summaries),
        weighting='UNIFORM_NON_NATIVE_CONTROL_MEAN_PER_SOURCE_EVENT_SLOT_WITHIN_ORIGINAL_CLOSE_SIDE_1H_DIRECTION',
        same_horizon_within_each_stratum=True,actual_cash_or_fees_compared=False,
        control_rule_is_market_admitted=False,statistical_holdout=False,independent_trade_sample=False,
        executable_portfolio_or_causal_alpha=False,threshold_search=False,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE',economic_cure=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();raw=a.source.read_bytes()
    if a.source.suffix=='.gz':raw=gzip.decompress(raw)
    out=analyze(json.loads(raw))
    out['input_sha256']=hashlib.sha256(raw).hexdigest()
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k not in ('rows','strata')}))


if __name__=='__main__':main()
