"""Matched-clock MARK/public evidence and exact-owned Algo, not new trading rules."""
import argparse
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path


def analyze(public,mark,algos,cohort):
    pi={r['candidate']:r for r in public['rows']};mi={r['candidate']:r for r in mark['rows']};ai={r['candidate']:r for r in algos['rows']}
    ids={r['successor_candidate_id'] for r in cohort['rows']}
    if not len(ids)==len(pi)==len(mi)==len(ai)==6 or ids!=set(pi) or ids!=set(mi) or ids!=set(ai):raise ValueError('six_membership')
    rows=[]
    for cid in sorted(ids):
        p,m,a=pi[cid],mi[cid],ai[cid];o=cohort['owners'][cid]
        if any(r['symbol']!=p['symbol'] or r['side']!=p['side'] for r in (m,a)):raise ValueError('owner_identity')
        if not m['ok'] or not m['complete_grid'] or not a['ok'] or not a['exact_owned_child']:raise ValueError('exact_evidence_required')
        algo=a['algo'];exit=a['saved_exit'];sign=D(1 if p['side']=='long' else -1)
        if algo['workingType']!='MARK_PRICE' or algo['orderType']!='STOP_MARKET' or algo['algoStatus']!='FINISHED':raise ValueError('actual_stop_semantics')
        if str(algo['actualOrderId'])!=str(exit['orderId']) or D(str(algo['actualQty']))!=D(exit['executedQty']):raise ValueError('child_quantity')
        if not p['entry_ms']<=int(algo['createTime'])<=int(algo['triggerTime'])<=p['exit_ms']:raise ValueError('algo_lifecycle_clock')
        trigger=int(algo['triggerTime']);price=D(str(algo['triggerPrice']))
        tb=[b for b in m['bars'] if b['open_time']<=trigger<=b['close_time']]
        if len(tb)!=1:raise ValueError('trigger_minute_missing')
        touched=D(tb[0]['low'])<=price if sign>0 else D(tb[0]['high'])>=price
        entry=D(o['entry_order']['avgPrice']);raw_stop=D(str(o['original_stop_price']));risk=sign*(entry-raw_stop)
        if risk<=0:raise ValueError('risk')
        mc={b['close_time']:b for b in m['bars']};points=[]
        for key,vs in sorted(p['public_bar_variants'].items(),key=lambda x:int(x[0])):
            t=int(key)
            if not p['entry_ms']<t<=trigger:continue
            if t not in mc:raise ValueError('matched_mark_close_missing')
            prices={D(str(b['close'])) for b in vs}
            if len(prices)!=1:raise ValueError('public_close_conflict')
            pub=next(iter(prices));mark_close=D(mc[t]['close'])
            points.append(dict(close_time=t,public_close=str(pub),mark_close=str(mark_close),
                public_r=str(sign*(pub-entry)/risk),mark_r=str(sign*(mark_close-entry)/risk),
                signed_basis_r=str(sign*(mark_close-pub)/risk)))
        original=D(p['initial_emitted_stop'])
        rows.append(dict(candidate=cid,symbol=p['symbol'],side=p['side'],outcome=p['outcome'],
            exact_owned_child=True,working_type=algo['workingType'],trigger_time=trigger,trigger_price=str(price),
            initial_emitted_stop=str(original),raw_initial_stop=str(raw_stop),
            closing_stop_was_original=price==original,trigger_minute_ohlc_compatible=touched,
            mark_tick_price_at_trigger_unavailable=True,points=points,
            last_matched_point=points[-1] if points else None,realized_exit=D(exit['avgPrice']).to_eng_string(),
            entry_fill_to_closing_stop_create_ms=int(algo['createTime'])-p['entry_ms'],
            trigger_to_exit_update_ms=p['exit_ms']-trigger))
    return dict(rows=rows,denominator=6,signed_demo_gets=algos['signed_demo_gets'],anonymous_demo_gets=mark['attempted_demo_gets'],
        exchange_writes=0,runtime_writes=0,price_bases_not_assumed_equal=True,
        economic_validation=False,current_exchange_inventory_verified=False,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for k in ('public','mark','algos','cohort','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('public','mark','algos','cohort')}
    result=analyze(*(json.loads(raw[k]) for k in ('public','mark','algos','cohort')))
    result['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(denominator=6,cases=[{k:v for k,v in r.items() if k not in ('points',)} for r in result['rows']])))


if __name__=='__main__':main()
