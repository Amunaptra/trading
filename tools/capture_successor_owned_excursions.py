"""Exact-candidate existing Mark excursion evidence; no new telemetry/API."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def ms(value):return int(datetime.fromisoformat(value).timestamp()*1000)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--current',type=Path,default=STAGE/'successor_current_loss_delta_20261014_post_fee_v1.json')
    p.add_argument('--prior',type=Path,default=STAGE/'successor_current_loss_delta_20261013T1710_v1.json');args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    if any(p.resolve().parent!=STAGE or p.stat().st_size>16*1024**2 for p in (args.current,args.prior)):raise ValueError('staged_snapshot_scope_or_bound')
    current_raw=args.current.read_bytes()
    prior_raw=args.prior.read_bytes()
    current=json.loads(current_raw);prior=json.loads(prior_raw)
    old={r['successor_candidate_id'] for r in prior['new_rows']}
    selected=[r for r in current['new_rows'] if r['successor_candidate_id'] not in old]
    raw=(ROOT/'execution_layer_v4/runtime/profit_lock_peaks.json').read_bytes()
    if len(raw)>16*1024**2:raise ValueError('bounded_existing_peak_snapshot')
    doc=json.loads(raw);rows=[]
    for row in selected:
        candidate=row['successor_candidate_id']
        key=current['new_owners'][candidate]['intent']['source_plan']['execution_identity']
        if key!='successor_v2:'+candidate:raise ValueError('exact_current_owner_execution_identity')
        peak=doc.get('peaks',{}).get(key)
        item=dict(candidate=candidate,symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
            opened_at=row['opened_at'],closed_at=row['closed_at'],canonical_net=row['net_pnl_usdt'],
            peak_identity=key,observed_peak=peak,complete_tick_path_available=False)
        if peak is None:item['quality']='EXACT_OWNER_PEAK_NOT_RETAINED'
        elif peak['symbol']!=row['symbol'] or peak['side']!=row['side']:raise ValueError('foreign_peak_identity')
        else:
            item['first_tracking_delay_ms']=ms(peak['first_seen_at'])-ms(row['opened_at'])
            item['peak_timestamp_within_owned_interval']=ms(row['opened_at'])<=ms(peak['peak_at'])<=ms(row['closed_at'])
            item['quality']='OBSERVED_MARK_PREFIX_NOT_COMPLETE_MFE' if item['peak_timestamp_within_owned_interval'] else 'PEAK_OUTSIDE_OWNED_INTERVAL'
        rows.append(item)
    result=dict(rows=rows,expected=len(selected),matched=sum(r['observed_peak'] is not None for r in rows),
        peak_source_updated_at=doc.get('updated_at'),peak_source_sha256=hashlib.sha256(raw).hexdigest(),
        current_sha256=hashlib.sha256(current_raw).hexdigest(),prior_sha256=hashlib.sha256(prior_raw).hexdigest(),
        financial_writes=0,exchange_requests=0,runtime_authority='NONE',economic_cure=False)
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
