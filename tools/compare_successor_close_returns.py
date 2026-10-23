"""Equal-clock close returns; separate from existing OHLC block comparison."""
import argparse,json,hashlib
from collections import Counter
from decimal import Decimal as D
from pathlib import Path
from statistics import median


def number(raw):
    if isinstance(raw,bool):raise ValueError('boolean_price')
    v=D(str(raw))
    if not v.is_finite() or v<=0:raise ValueError('invalid_price')
    return v


def measure(mark,source,public):
    if not(mark['candidate']==source['candidate']==public['candidate']):raise ValueError('identity_mismatch')
    if not(mark['symbol']==source['symbol']==public['symbol'] and mark['side']==source['side']==public['side']):raise ValueError('market_identity_mismatch')
    if mark.get('ok') is not True or mark.get('complete_grid') is not True:raise ValueError('mark_grid_incomplete')
    p=source['pattern'];clock=p['signal_close_time'];sign=D(1 if mark['side']=='long' else -1)
    baseline=number(p['signal_reference']);risk=sign*(baseline-number(p['stop_price']))
    if risk<=0:raise ValueError('risk_invalid')
    marks={b['close_time']:b for b in mark['bars']}
    if len(marks)!=len(mark['bars']):raise ValueError('mark_duplicate_clock')
    if clock not in marks:raise ValueError('signal_mark_missing')
    if clock in source.get('conflicting_close_times',[]):raise ValueError('signal_public_price_conflict')
    demo_baseline=number(marks[clock]['close']);seen=set();pairs=[];conflicts=[]
    public_bars=public.get('public_post_bars',public.get('closed_post_bars'))
    if public_bars is None:raise ValueError('public_post_bars_missing')
    for bar in sorted(public_bars,key=lambda b:b['close_time']):
        t=bar['close_time']
        if t in seen:raise ValueError('public_duplicate_clock')
        seen.add(t)
        if not clock<t<=mark['exit_ms'] or t not in marks:continue
        if t in public.get('conflicting_close_times',[]):conflicts.append(t);continue
        pub=sign*(number(bar['close'])-baseline)/risk
        demo=sign*(number(marks[t]['close'])-demo_baseline)/risk
        pairs.append(dict(close_time=t,public_return_r=str(pub),demo_return_r=str(demo),
                          demo_minus_public_r=str(demo-pub),opposite_sign=pub*demo<0))
    return dict(candidate=mark['candidate'],symbol=mark['symbol'],side=mark['side'],outcome=mark['outcome'],pairs=pairs,
                matched=len(pairs),conflicting_post_clocks=conflicts,
                quality='MATCHED_WITH_UNKNOWN_CLOCKS' if conflicts and pairs else 'UNKNOWN_CONFLICT' if conflicts
                    else 'MATCHED' if pairs else 'NO_MATCHED_FULL_5M_CLOSE',
                median_absolute_difference_r=str(median(abs(D(v['demo_minus_public_r'])) for v in pairs)) if pairs else None,
                max_absolute_difference_r=str(max(abs(D(v['demo_minus_public_r'])) for v in pairs)) if pairs else None,
                opposite_sign_closes=sum(v['opposite_sign'] for v in pairs),
                origin='EACH_MARKET_OWN_SIGNAL_CLOSE',denominator='SAME_PUBLIC_SIGNAL_STOP_RISK')


def analyze(mark,source,public):
    def index(rows):
        result={r['candidate']:r for r in rows}
        if len(result)!=len(rows):raise ValueError('duplicate_candidate')
        return result
    m=index(mark['rows']);s=index(source['rows']);p=index(public['rows'])
    if not(m.keys()==s.keys()==p.keys()):raise ValueError('population_identity_mismatch')
    rows=[];unknown=[]
    for cid,r in m.items():
        try:rows.append(measure(r,s[cid],p[cid]))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=cid,reason=str(exc)))
    groups=[]
    for side in ('all','long','short'):
        for outcome in ('stop','profit_lock','tp1'):
            chosen=[r for r in rows if (side=='all' or r['side']==side) and r['outcome']==outcome]
            pairs=[v for r in chosen for v in r['pairs']]
            per_trade=[D(r['median_absolute_difference_r']) for r in chosen if r['matched']]
            per_bar=[abs(D(v['demo_minus_public_r'])) for v in pairs]
            groups.append(dict(side=side,outcome=outcome,trades=len(chosen),matched_trades=len(per_trade),matched_closes=len(pairs),
                               median_trade_absolute_difference_r=str(median(per_trade)) if per_trade else None,
                               median_pooled_close_absolute_difference_r=str(median(per_bar)) if per_bar else None,
                               opposite_sign_closes=sum(v['opposite_sign'] for v in pairs)))
    return dict(denominator=len(m),rows=rows,unknown=unknown,groups=groups,
                quality=dict(Counter(r['quality'] for r in rows)),
                limitations=['Public postbars from older extraction NOT newly chain-verified',
                             'Public Last versus Demo Mark are different price definitions',
                             'Closed-price return similarity does not prove equal wick triggers or liquidity',
                             'Matched close pooling overweights longer trades; per-trade summary separate',
                             'Closing partial candle excluded; first candle may contain pre-fill seconds'],
                exchange_requests=0,financial_writes=0,threshold_search=False,economic_validation=False,
                runtime_authority='NONE',execution_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for n in ('mark','source','public','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();paths=[a.mark,a.source,a.public]
    for path in paths:
        if path.stat().st_size>32*1024**2:raise ValueError('input_bound')
    result=analyze(*[json.loads(path.read_bytes()) for path in paths])
    result['hashes']={path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in paths+[Path(__file__)]}
    with a.output.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':main()
