"""Public closed-bar path audit, NOT Demo mark triggers or fill attribution."""
from collections import defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
import argparse,json,hashlib
from pathlib import Path
from tools.read_successor_committed_window import scan


def measure(row,owner,variants):
    signal=owner['signal_plan'];entry=D(owner['entry_order']['avgPrice'])
    stop=D(signal['stop_price']);sign=D(1 if row['side']=='long' else -1)
    risk=sign*(entry-stop)
    if risk<=0:raise ValueError('invalid_initial_risk')
    end=int(datetime.fromisoformat(row['closed_at']).timestamp()*1000)
    start=signal['close_time'];wanted=list(range(start+300000,end+1,300000))
    bars=[];missing=[];conflicts=[]
    for at in wanted:
        v=variants.get(at,[])
        if not v:missing.append(at);continue
        if len({tuple(D(str(b[k])) for k in ('open','high','low','close')) for b in v})!=1:
            conflicts.append(at);continue
        bars.append(min(v,key=lambda b:b['received_at_ms']))
    events=[]
    for b in bars:
        favorable=sign*(D(str(b['high' if sign==1 else 'low']))-entry)/risk
        adverse=-sign*(D(str(b['low' if sign==1 else 'high']))-entry)/risk
        close=sign*(D(str(b['close']))-entry)/risk
        boundary=D(str(signal['frozen_breakout_level']))
        events.append(dict(close_time=b['close_time'],favorable_upper_r=str(favorable),adverse_upper_r=str(adverse),
                           close_r=str(close),closed_back_inside_frozen_base=sign*(D(str(b['close']))-boundary)<0))
    return dict(candidate=row['successor_candidate_id'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
                net=row['net_pnl_usdt'],missing=missing,conflicts=conflicts,events=events,
                quality='UNKNOWN' if missing or conflicts else 'COMPLETE_CLOSED_BARS',
                closing_partial_bar_excluded=True,first_bar_may_include_pre_fill_seconds=True,
                public_ohlc_not_demo_mark=True,fill_risk=str(risk),
                first_back_inside=next((e['close_time'] for e in events if e['closed_back_inside_frozen_base']),None))


def main():
    p=argparse.ArgumentParser()
    for n in ('root','cohort','sources','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();cohort=json.loads(a.cohort.read_bytes());source=json.loads(a.sources.read_bytes())
    symbols={r['symbol'] for r in cohort['rows']}
    start=min(o['signal_plan']['close_time'] for o in cohort['owners'].values())
    end=max(int(datetime.fromisoformat(r['closed_at']).timestamp()*1000) for r in cohort['rows'])
    bars=defaultdict(lambda:defaultdict(list));retained=0
    def visit(event):
        nonlocal retained
        k=event.get('kind')
        receipts=[event['receipt']] if k=='LIVE_CLOSED_RECEIPT' else event.get('receipts',[]) if k=='REST_HISTORY_OBSERVATION' else []
        for b in receipts:
            if b.get('symbol') not in symbols or not start<b.get('close_time',0)<=end:continue
            if b.get('market_environment')!='binance_usdm_public' or b.get('closed') is not True or b.get('timeframe')!='5m':raise ValueError('foreign_receipt')
            values=[D(str(b[key])) for key in ('open','high','low','close')]
            if not all(v.is_finite() and v>0 for v in values):raise ValueError('invalid_price')
            v=bars[b['symbol']][b['close_time']]
            if not any(old['source_ref']==b['source_ref'] for old in v):
                if len(v)>=16:raise ValueError('variant_bound')
                v.append(b);retained+=1
                if retained>64000:raise ValueError('receipt_bound')
    proof=scan(a.root/'data_lake/cpc_successor/entry_v2_coverage',datetime.fromtimestamp(start/1000,timezone.utc).date().isoformat(),visit,
               captured=source['proof']['captured_head'])
    rows=[measure(r,cohort['owners'][r['successor_candidate_id']],bars[r['symbol']]) for r in cohort['rows']]
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    result=dict(rows=rows,proof=proof,source_hashes=dict(cohort=sha(a.cohort),sources=sha(a.sources),runner=sha(Path(__file__))),
                exchange_requests=0,financial_writes=0,economic_validation=False)
    with a.output.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps({'rows':len(rows),'unknown':sum(r['quality']=='UNKNOWN' for r in rows),'scanned_bytes':proof['scanned_bytes']}))


if __name__=='__main__':main()
