"""Aligned observed Public-last/Demo-mark paths. No assumed venue equivalence."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median
from tools.analyze_successor_demo_mark_paths import emitted_geometry

FIVE=300_000


def aggregate_demo(bars,start,step):
    group=[b for b in bars if start<=b['open_time']<start+FIVE]
    if step not in (60_000,FIVE) or len(group)!=FIVE//step:
        raise ValueError('demo_aligned_block_incomplete')
    group.sort(key=lambda b:b['open_time'])
    if [b['open_time'] for b in group]!=list(range(start,start+FIVE,step)):
        raise ValueError('demo_aligned_block_gap')
    return dict(open_time=start,close_time=start+FIVE-1,
        high=max(float(b['high']) for b in group),low=min(float(b['low']) for b in group),
        close=float(group[-1]['close']))


def compare(public,demo,owner):
    if any(public[k]!=demo[k] for k in ('candidate','symbol','side','outcome')):
        raise ValueError('cohort_identity_mismatch')
    if demo.get('ok') is not True or demo.get('complete_grid') is not True:
        raise ValueError('demo_grid_invalid')
    first=demo['entry_ms']//FIVE*FIVE;last=demo['exit_ms']//FIVE*FIVE
    bars={b['close_time']:b for b in public['causal_pre_bars']+public['public_post_bars']}
    selected=[];mark=[]
    for start in range(first,last+FIVE,FIVE):
        end=start+FIVE-1
        if end in public['conflicting_close_times']:
            raise ValueError('public_overlap_price_conflict')
        if end not in bars:raise ValueError('public_overlap_bar_missing')
        selected.append(bars[end])
        mark.append(aggregate_demo(demo['bars'],start,demo['interval_ms']))
    stop,target=emitted_geometry(owner,demo)
    sign=1 if demo['side']=='long' else -1
    entry=float(demo['actual_entry']);rawrisk=sign*(entry-float(demo['original_stop']))
    if rawrisk<=0:raise ValueError('rawrisk_invalid')
    fav='high' if sign>0 else 'low';adv='low' if sign>0 else 'high'
    sl=lambda b:float(b['low'])<=stop if sign>0 else float(b['high'])>=stop
    tp=lambda b:float(b['high'])>=target if sign>0 else float(b['low'])<=target
    public_sl=any(sl(b) for b in selected);mark_sl=any(sl(b) for b in mark)
    p_mfe=max(sign*(float(b[fav])-entry)/rawrisk for b in selected)
    m_mfe=max(sign*(float(b[fav])-entry)/rawrisk for b in mark)
    # Identical 5m blocks, potentially including data before entry/after exit.
    basis=[10000*(m['close']/float(p['close'])-1) for p,m in zip(selected,mark)]
    return dict(candidate=demo['candidate'],symbol=demo['symbol'],side=demo['side'],outcome=demo['outcome'],
        public_stop_seen_in_overlapping_blocks=public_sl,demo_mark_stop_seen_in_same_blocks=mark_sl,
        stop_seen_demo_mark_not_public=mark_sl and not public_sl,
        public_target_seen_in_overlapping_blocks=any(tp(b) for b in selected),
        demo_mark_target_seen_in_same_blocks=any(tp(b) for b in mark),
        public_mfe_upper_same5m_r=p_mfe,demo_mark_mfe_upper_same5m_r=m_mfe,
        public_mae_upper_same5m_r=max(-sign*(float(b[adv])-entry)/rawrisk for b in selected),
        demo_mark_mae_upper_same5m_r=max(-sign*(float(b[adv])-entry)/rawrisk for b in mark),
        max_abs_aligned_close_basis_bps=max(abs(v) for v in basis),
        blocks=len(selected),risk_denominator='RAW_PLAN_FROM_ACTUAL_ENTRY',
        window_role='SAME_5M_OVERLAPPING_ENTRY_EXIT_BLOCKS_NOT_EXACT_TRADE_PATH',
        basis_role='PUBLIC_LAST_VS_DEMO_MARK_NOT_FILL_SLIPPAGE_OR_PROOF_DEMO_FAULT')


def analyze(public,demo,owners):
    p={r['candidate']:r for r in public['rows']};o={r['candidate']:r for r in owners['rows']}
    if len(p)!=len(public['rows']) or len(o)!=len(owners['rows']):raise ValueError('duplicate_cohort_identity')
    rows=[];unknown=[]
    for d in demo['rows']:
        try:rows.append(compare(p[d['candidate']],d,o[d['candidate']]))
        except (ValueError,KeyError,TypeError) as exc:
            unknown.append(dict(candidate=d.get('candidate'),reason=str(exc)))
    summaries=[]
    for outcome in ('stop','profit_lock','tp1'):
        group=[r for r in rows if r['outcome']==outcome]
        summaries.append(dict(outcome=outcome,count=len(group),
            mark_stop_not_public=sum(r['stop_seen_demo_mark_not_public'] for r in group),
            public_stop_seen=sum(r['public_stop_seen_in_overlapping_blocks'] for r in group),
            public_favorable_below_half_r=sum(r['public_mfe_upper_same5m_r']<.5 for r in group),
            medians={k:median(r[k] for r in group) for k in ('public_mfe_upper_same5m_r',
                'demo_mark_mfe_upper_same5m_r','max_abs_aligned_close_basis_bps')} if group else {}))
    return dict(rows=rows,unavailable=unknown,summaries=summaries,
        exchange_requests=0,financial_writes=0,threshold_search=False,economic_counterfactual=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('public','demo','owners','output'):parser.add_argument(name,type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_artifact_required')
    inputs={};hashes={}
    for name in ('public','demo','owners'):
        raw=getattr(args,name).read_bytes()
        if len(raw)>32*1024**2:raise ValueError('cold_input_bound')
        inputs[name]=json.loads(raw);hashes[name]=hashlib.sha256(raw).hexdigest()
    proof=analyze(**inputs);proof['source_hashes']=hashes
    args.output.write_text(json.dumps(proof,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in proof.items() if k!='rows'}))

if __name__=='__main__':main()
