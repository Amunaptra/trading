"""Exact source/causal-context extraction for all newly frozen natural closures."""
import argparse
from collections import defaultdict,Counter
from datetime import datetime,timezone
from decimal import Decimal
import hashlib,json
from pathlib import Path
from tools.read_successor_committed_window import scan
from tools.extract_successor_holdout_evidence import choose_pattern
from tools.extract_successor_frozen_contexts import select_context

FIVE=300000


def assemble(cohort,patterns,bar_variants,contexts):
    rows=[];unknown=[]
    for r in cohort['rows']:
        cid=r['successor_candidate_id'];owner=cohort['owners'].get(cid)
        if owner is None:unknown.append(dict(candidate=cid,reason='immutable_owner_missing'));continue
        signal=owner['signal_plan']
        p=choose_pattern(patterns.get((r['symbol'],r['side'],signal['close_time']),[]),signal)
        if p is None:unknown.append(dict(candidate=cid,reason='exact_causal_pattern_missing'));continue
        pre=[];conflicts=[]
        for clock,variants in sorted(bar_variants.get(r['symbol'],{}).items()):
            if not p['decision_time']-6*3600000<=clock<=p['signal_close_time']:continue
            causal=[v for v in variants if v['received_at_ms']<=p['as_of_ms']]
            if not causal:continue
            if len({tuple(Decimal(str(v[k])) for k in ('open','high','low','close')) for v in causal})>1:conflicts.append(clock)
            pre.append(min(causal,key=lambda b:b['received_at_ms']))
        row=dict(candidate=cid,symbol=r['symbol'],side=r['side'],outcome=r['outcome'],net=r['net_pnl_usdt'],
            opened_at=r['opened_at'],closed_at=r['closed_at'],cohort=r['cohort'],pattern=p,
            causal_pre_bars=pre,conflicting_close_times=conflicts,original_geometry=owner['intent']['source_plan'])
        context,conflict,count=select_context(contexts.get((r['symbol'],p['decision_time']),[]),row)
        row.update(context=context,conflicting_context=conflict,causal_context_variants=count)
        clocks={b['close_time'] for b in pre}
        row['missing_pre_close_times']=[t for t in range(p['decision_time']-6*3600000,p['signal_close_time']+1,FIVE) if t not in clocks]
        rows.append(row)
    return dict(rows=rows,unknown=unknown)


def main():
    parser=argparse.ArgumentParser()
    for key in ('root','cohort','output'):parser.add_argument(key,type=Path)
    parser.add_argument('--expected-count',type=int,default=43)
    a=parser.parse_args()
    if a.output.exists():raise ValueError('immutable_new_output_required')
    raw=a.cohort.read_bytes();cohort=json.loads(raw)
    if not 1<=a.expected_count<=512:raise ValueError('cold_cohort_bound')
    if len(cohort['rows'])!=a.expected_count or len(cohort['owners'])!=a.expected_count:
        raise ValueError('full_frozen_cohort_required')
    wanted={(r['symbol'],r['side'],cohort['owners'][r['successor_candidate_id']]['signal_plan']['close_time']) for r in cohort['rows']}
    symbols={s for s,_,_ in wanted};start=min(t for _,_,t in wanted)-7*3600000;end=max(t for _,_,t in wanted)
    context_keys={(s,(t//3600000)*3600000-1) for s,_,t in wanted}
    patterns=defaultdict(list);bars=defaultdict(lambda:defaultdict(list));contexts=defaultdict(list);counts=Counter();retained=0
    def visit(row):
        nonlocal retained
        counts[row['kind']]+=1;kind=row['kind']
        if kind=='CONTEXT_FROZEN' and (row.get('symbol'),row.get('decision_time')) in context_keys:
            contexts[(row['symbol'],row['decision_time'])].append(row)
        elif kind=='PATTERN_EVALUATION':
            for side,p in (row.get('results') or {}).items():
                key=(row.get('symbol'),side,p.get('signal_close_time'))
                if key in wanted:patterns[key].append(p)
        elif kind in ('LIVE_CLOSED_RECEIPT','REST_HISTORY_OBSERVATION'):
            receipts=[row['receipt']] if kind=='LIVE_CLOSED_RECEIPT' else row.get('receipts',[])
            for r in receipts:
                if r.get('symbol') not in symbols or not start<=r.get('close_time',0)<=end:continue
                if r.get('market_environment')!='binance_usdm_public' or r.get('closed') is not True or r.get('timeframe')!='5m':
                    raise ValueError('foreign_receipt')
                values=[Decimal(str(r[k])) for k in ('open','high','low','close')]
                if not all(v.is_finite() and v>0 for v in values):raise ValueError('invalid_receipt_price')
                target=bars[r['symbol']][r['close_time']]
                if not any(v['source_ref']==r['source_ref'] for v in target):
                    if len(target)>=16:raise ValueError('receipt_variant_bound')
                    target.append(r);retained+=1
            if retained>64000:raise ValueError('retained_receipt_bound')
    start_day=datetime.fromtimestamp(start/1000,timezone.utc).date().isoformat()
    proof=scan(a.root/'data_lake/cpc_successor/entry_v2_coverage',start_day,visit)
    result=assemble(cohort,patterns,bars,contexts)
    result.update(proof=proof,event_counts=dict(counts),cohort_sha256=hashlib.sha256(raw).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        reader_sha256=hashlib.sha256((Path(__file__).parent/'read_successor_committed_window.py').read_bytes()).hexdigest(),
        exchange_requests=0,financial_writes=0,runtime_authority='NONE',execution_authority='NONE',economic_validation=False)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(rows=len(result['rows']),unknown=result['unknown'],proof=proof,
        contexts=sum(r['context'] is not None for r in result['rows']),context_conflicts=sum(r['conflicting_context'] for r in result['rows']),
        price_conflicts=sum(bool(r['conflicting_close_times']) for r in result['rows']),
        missing_pre_windows=sum(bool(r['missing_pre_close_times']) for r in result['rows']))))


if __name__=='__main__':main()
