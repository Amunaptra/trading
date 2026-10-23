"""Separate actual source/open/close epochs; do not credit fixes with old trades."""
import argparse
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path


def ms(value):return int(datetime.fromisoformat(value).timestamp()*1000)


def epoch(at,fee_at,read_at):
    return 'BEFORE_FEE_FIX' if at<fee_at else 'FEE_FIXED_BEFORE_READ_RELOAD' if at<read_at else 'AFTER_READ_RELOAD'


def summary(rows):
    return dict(count=len(rows),outcomes=dict(Counter(r['outcome'] for r in rows)),
        gross=str(sum((D(r['gross']) for r in rows),D(0))),
        recorded_fees=str(sum((D(r['commission']) for r in rows),D(0))),
        net=str(sum((D(r['net']) for r in rows),D(0))),
        funding_asof_cash=str(sum((D(r['funding_asof_cash']) for r in rows if r['funding_asof_cash'] is not None),D(0))),
        funding_final_count=sum(r['funding_final_settlement'] is True for r in rows),
        net_r_sum=str(sum((D(r['net_r_actual_stop']) for r in rows),D(0))),
        symbols=len({r['symbol'] for r in rows}),source_clocks=len({r['source_close'] for r in rows}))


def analyze(review,snapshot,fee_proof,read_proof):
    if review['actual_new_count']!=len(review['rows']):raise ValueError('complete_new_cash_cohort')
    fee_at=fee_proof['deployment']['applied_at_ms'];read_at=ms(read_proof['deployment']['feed_after']['StartedAt'])
    if not fee_at<read_at:raise ValueError('ordered_deploy_epochs')
    seen=set();rows=[]
    for r in review['rows']:
        cid=r['candidate']
        if cid in seen:raise ValueError('duplicate_candidate')
        seen.add(cid)
        if not r['canonical_order_cash_exact'] or not r['initial_bracket_recorded_and_child_matched']:raise ValueError('owned_cash_required')
        if D(r['gross'])-D(r['commission'])!=D(r['net']):raise ValueError('cash_identity')
        plan=snapshot['new_owners'][cid]['intent']['successor_signal_plan']
        if (plan['candidate_id'],plan['symbol'],plan['side'],plan['close_time'])!=(cid,r['symbol'],r['side'],r['source_close']):raise ValueError('original_source_identity')
        prepared=plan['prepared_at_ms'];opened=ms(r['opened_at']);closed=ms(r['closed_at'])
        if not r['source_close']<prepared<=opened<closed:raise ValueError('original_ownership_clock')
        if closed>ms(snapshot['captured_at']):raise ValueError('future_closure')
        risk=D(r['exchange_trigger_risk'])
        if risk<=0:raise ValueError('positive_actual_risk')
        row=dict(r,source_prepared_at_ms=prepared,source_epoch=epoch(prepared,fee_at,read_at),
            opened_epoch=epoch(opened,fee_at,read_at),closed_epoch=epoch(closed,fee_at,read_at),
            net_r_actual_stop=str(D(r['net'])/risk),
            original_source_hour=(r['source_close']//3600000)*3600000,
            inherits_pre_fee_fix_position=opened<fee_at<=closed)
        rows.append(row)
    groups=defaultdict(list)
    for r in rows:
        for key in ('ALL',r['side'],'source:'+r['source_epoch'],'opened:'+r['opened_epoch'],
                    'closed:'+r['closed_epoch'],r['side']+':source:'+r['source_epoch']):groups[key].append(r)
    grouped={k:summary(v) for k,v in sorted(groups.items())}
    coin=defaultdict(list);hours=defaultdict(list)
    for r in rows:coin[(r['symbol'],r['side'])].append(r);hours[(r['original_source_hour'],r['side'])].append(r)
    concentration=[dict(symbol=k[0],side=k[1],**summary(v),candidates=[r['candidate'] for r in v]) for k,v in sorted(coin.items())]
    concentration.sort(key=lambda r:(D(r['net']),r['symbol'],r['side']))
    clock_groups=[dict(source_hour_utc=datetime.fromtimestamp(k[0]/1000,timezone.utc).isoformat(),
        side=k[1],**summary(v)) for k,v in sorted(hours.items())]
    return dict(rows=rows,groups=grouped,symbol_side_concentration=concentration,source_hour_groups=clock_groups,
        fee_fix_applied_at_ms=fee_at,read_fix_feed_started_at_ms=read_at,captured_at=snapshot['captured_at'],
        closure_delta_selection_not_full_source_opportunity_cohort=True,post_change_performance_proves_causality=False,
        funding_separate_asof_not_final=True,open_positions_not_flat_or_pnl_inferred=True,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE',economic_cure=False)


def main():
    p=argparse.ArgumentParser()
    for k in ('review','snapshot','fee-proof','read-proof','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw={k:getattr(a,k).read_bytes() for k in ('review','snapshot','fee_proof','read_proof')}
    review=json.loads(raw['review']);snapshot=json.loads(raw['snapshot'])
    if review['input_sha256']['current']!=hashlib.sha256(raw['snapshot']).hexdigest():raise ValueError('current_snapshot_pin')
    out=analyze(review,snapshot,json.loads(raw['fee_proof']),json.loads(raw['read_proof']))
    out['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()};out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k not in ('rows','symbol_side_concentration','source_hour_groups')}))


if __name__=='__main__':main()
