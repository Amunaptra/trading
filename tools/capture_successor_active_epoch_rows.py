"""Nonterminal ledger exposure only, not a signed exchange position inventory."""
import argparse
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.analyze_successor_change_epochs import epoch,ms


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    fee=json.loads((STAGE/'profit_lock_fee_profile_live_proof_20261014_v1.json').read_bytes())
    read=json.loads((STAGE/'commission_receive_window_live_proof_20261014_v2.json').read_bytes())
    fee_at=fee['deployment']['applied_at_ms'];read_at=ms(read['deployment']['feed_after']['StartedAt'])
    frozen_raw=(STAGE/'successor_current_loss_delta_20261014T1740_v1.json').read_bytes();frozen=json.loads(frozen_raw)
    cutoff=ms(frozen['captured_at']);closed_ids={r['successor_candidate_id'] for r in frozen['new_rows']}
    path=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3';rows=[];post_read=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        raw=list(db.execute("SELECT candidate,symbol,state,payload FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED') ORDER BY candidate LIMIT 65"))
        if len(raw)>64:raise ValueError('bounded_active_ledger_read')
        for cid,symbol,state,payload in raw:
            if len(payload.encode())>262144:raise ValueError('owner_payload_bound')
            owner=json.loads(payload);plan=(owner.get('intent') or {}).get('successor_signal_plan') or owner.get('signal_plan')
            if not plan or plan['candidate_id']!=cid or plan['symbol']!=symbol:raise ValueError('source_owner_identity')
            intent=owner.get('intent') or {};order=owner.get('entry_order') or {}
            rows.append(dict(candidate=cid,symbol=symbol,side=plan['side'],ledger_state=state,
                source_close=plan['close_time'],source_prepared_at_ms=plan['prepared_at_ms'],
                source_epoch=epoch(plan['prepared_at_ms'],fee_at,read_at),fill_verified=intent.get('fill_verified'),
                entry_order_status=order.get('status'),entry_order_created_at_ms=order.get('time'),
                recorded_quantity=intent.get('executed_quantity'),recorded_entry_price=intent.get('entry_price'),
                canonical_flat_or_unrealized_pnl_verified=False))
        cohort_raw=list(db.execute('SELECT candidate,symbol,state,payload FROM reservations WHERE expires>=? AND expires<=? ORDER BY candidate LIMIT 257',(read_at,cutoff+15000)))
        if len(cohort_raw)>256:raise ValueError('bounded_post_read_reservation_cohort')
        for cid,symbol,state,payload in cohort_raw:
            if len(payload.encode())>262144:raise ValueError('owner_payload_bound')
            owner=json.loads(payload);plan=(owner.get('intent') or {}).get('successor_signal_plan') or owner.get('signal_plan')
            if not plan or not read_at<=plan['prepared_at_ms']<=cutoff:continue
            if plan['candidate_id']!=cid or plan['symbol']!=symbol:raise ValueError('cohort_identity')
            intent=owner.get('intent') or {};order=owner.get('entry_order') or {}
            post_read.append(dict(candidate=cid,symbol=symbol,side=plan['side'],ledger_state_at_later_capture=state,
                source_close=plan['close_time'],source_prepared_at_ms=plan['prepared_at_ms'],
                recorded_fill_verified=intent.get('fill_verified') is True,
                entry_order_created_at_ms=order.get('time'),entry_order_status_at_later_capture=order.get('status'),
                frozen_canonical_class='CLOSED_ELIGIBLE_IN_FROZEN_CAPTURE' if cid in closed_ids else 'OUTCOME_NOT_IN_FROZEN_ELIGIBLE_CLOSED_SNAPSHOT'))
        db.rollback()
    source=ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json';raw_status=source.read_bytes();status=json.loads(raw_status)
    out=dict(captured_at=datetime.now(timezone.utc).isoformat(),rows=rows,count=len(rows),
        post_read_reservation_cohort=post_read,post_read_source_cutoff_ms=cutoff,
        frozen_closed_snapshot_sha256=hashlib.sha256(frozen_raw).hexdigest(),
        missing_frozen_closure_not_assumed_open_or_lost=True,
        consumer_generated_at_ms=status['generated_at_ms'],consumer_state=status['state'],
        consumer_recorded_filled_reservations=status['counters']['current_filled_reservations'],
        consumer_sha256=hashlib.sha256(raw_status).hexdigest(),
        ledger_and_consumer_snapshots_atomic_together=False,exchange_inventory_read=False,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps(out))


if __name__=='__main__':main()
