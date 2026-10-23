"""Read the largest retained funding debit's public pre-entry observations.

Selection uses the realized debit, explicitly exploratory. Public settlements
are not Demo predicted funding and never prove the next charge was known.
"""
import argparse
from contextlib import closing
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    source_path=STAGE/'successor_current_loss_delta_20261014_post_fee_v1.json';raw=source_path.read_bytes();source=json.loads(raw)
    candidates=[r for r in source['new_rows'] if (r.get('funding_reconciliation') or {}).get('status')=='RECONCILED_AS_OF']
    row=min(candidates,key=lambda r:D(r['funding_reconciliation']['funding_cash_flow_usdt']))
    owner=source['new_owners'][row['successor_candidate_id']];signal=owner['intent']['successor_signal_plan']
    cutoff=signal['prepared_at_ms'];symbol=row['symbol']
    path=ROOT/'data_lake/cache/shared_public_market.sqlite'
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        values=[v[0] for v in db.execute("SELECT payload FROM observations WHERE kind='funding' AND symbol=? AND event<=? "
            "AND json_extract(payload,'$.received_at_ms')<=? ORDER BY event DESC,ref LIMIT 129",(symbol,cutoff,cutoff))]
        db.rollback()
    if len(values)>128 or any(len(v.encode())>65536 for v in values):raise ValueError('funding_read_bound')
    observations=[json.loads(v) for v in values]
    result=dict(candidate=row['successor_candidate_id'],symbol=symbol,side=row['side'],opened_at=row['opened_at'],
        closed_at=row['closed_at'],source_prepared_at_ms=cutoff,source_close=signal['close_time'],
        funding_reconciliation=row['funding_reconciliation'],quantity=row['qty'],entry_price=row['entry_price'],
        source_stop=signal['stop_price'],source_target=signal['target_price'],
        public_prepared_asof_funding_observations=observations,public_cache_history_complete=False,
        upcoming_demo_funding_known_at_entry_proved=False,selection='LARGEST_REALIZED_DEBIT_NOT_OUTCOME_INDEPENDENT',
        source_sha256=hashlib.sha256(raw).hexdigest(),exchange_requests=0,financial_writes=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='public_prepared_asof_funding_observations'}))
    print('public_pre_entry_observations='+str(len(observations)))


if __name__=='__main__':main()
