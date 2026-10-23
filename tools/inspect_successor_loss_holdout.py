"""Freeze genuinely later natural closes, without exchange IO or trading writes."""
from datetime import datetime, timezone
from decimal import Decimal
from collections import Counter
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT=Path('/srv/ai-server/trading')


def select(model, baseline):
    cutoff=datetime.fromisoformat(baseline['updated_at'])
    known={r['successor_candidate_id'] for r in baseline['rows']}
    selected=[]
    for row in model['closed_trades']:
        if row.get('engine')!='cpc_successor_entry_v2' or row.get('evaluation_eligible') is not True:
            continue
        if row.get('successor_candidate_id') in known:
            continue
        if datetime.fromisoformat(row['opened_at']) <= cutoff or datetime.fromisoformat(row['closed_at']) <= cutoff:
            continue
        selected.append({k:row.get(k) for k in ('successor_candidate_id','plan_hash','symbol','side',
            'opened_at','closed_at','entry_price','qty','outcome','net_pnl_usdt','evaluation_reason')})
    ids=[r['successor_candidate_id'] for r in selected]
    if any(not x for x in ids) or len(set(ids))!=len(ids):
        raise ValueError('holdout_identity_invalid')
    return selected


def main():
    baseline_path=ROOT/'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json'
    model_path=ROOT/'research_lab/reports/v4_closed_trades_db_read_model.json'
    with model_path.open('rb') as handle: raw=handle.read(8*1024**2+1)
    if len(raw)>8*1024**2: raise ValueError('model_read_bound')
    baseline_raw=baseline_path.read_bytes()
    baseline=json.loads(baseline_raw); model=json.loads(raw)
    if model.get('parity',{}).get('ok') is not True: raise ValueError('read_model_parity_not_ok')
    rows=select(model,baseline)
    with closing(sqlite3.connect((ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        for row in rows:
            owner=db.execute('SELECT state,payload FROM reservations WHERE candidate=?',(row['successor_candidate_id'],)).fetchone()
            if owner is None or owner[0]!='CLOSED': raise ValueError('holdout_closed_owner_missing')
            payload=json.loads(owner[1]);signal=payload.get('signal_plan') or {}
            if signal.get('candidate_id')!=row['successor_candidate_id'] or signal.get('plan_hash')!=row['plan_hash']:
                raise ValueError('holdout_immutable_signal_identity_mismatch')
            row['signal_plan']=signal
    proof=dict(rows=rows,count=len(rows),updated_at=model['updated_at'],
        cutoff=baseline['updated_at'],baseline_sha256=hashlib.sha256(baseline_raw).hexdigest(),
        model_sha256=hashlib.sha256(raw).hexdigest(),outcomes=dict(Counter(r['outcome'] for r in rows)),
        net=str(sum((Decimal(r['net_pnl_usdt']) for r in rows),Decimal(0))),
        selection='OPENED_AND_CLOSED_AFTER_FROZEN_COHORT_SNAPSHOT_NOT_USED_FOR_THRESHOLD_FITTING',
        completeness='BOUNDED_CANONICAL_READ_MODEL_NOT_FULL_EXCHANGE_HISTORY',
        exchange_requests=0,financial_writes=0)
    artifact=ROOT/'research_lab/reports'/('successor_loss_holdout_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    if artifact.exists(): raise ValueError('new_artifact_required')
    artifact.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps({**{k:v for k,v in proof.items() if k!='rows'},'report':str(artifact)}))


if __name__=='__main__':main()
