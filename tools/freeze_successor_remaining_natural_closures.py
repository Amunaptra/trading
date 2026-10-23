"""Freeze every unseen canonical natural close; no outcomes used for selection."""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime
from decimal import Decimal as D
import hashlib,json,sqlite3
from pathlib import Path

CUTOFF='2026-10-09T22:59:37.087000+00:00'


def select(model,known):
    if model.get('parity',{}).get('ok') is not True:raise ValueError('canonical_parity_not_ok')
    rows=[];ids=set();cutoff=datetime.fromisoformat(CUTOFF)
    for row in model['closed_trades']:
        if row.get('engine')!='cpc_successor_entry_v2' or row.get('evaluation_eligible') is not True:continue
        cid=row.get('successor_candidate_id')
        if not cid or cid in ids:raise ValueError('invalid_or_duplicate_candidate')
        ids.add(cid)
        if cid in known:continue
        opened=datetime.fromisoformat(row['opened_at']);closed=datetime.fromisoformat(row['closed_at'])
        if closed<opened:raise ValueError('closure_before_entry')
        cohort='AFTER_CUTOFF_OPEN_AND_CLOSE' if opened>cutoff and closed>cutoff else 'PREEXISTING_OR_DELAYED_CLOSURE'
        rows.append(dict(row,cohort=cohort))
    if len(rows)>512:raise ValueError('cold_cohort_resource_bound')
    return sorted(rows,key=lambda r:(r['closed_at'],r['successor_candidate_id']))


def summaries(rows):
    result=[]
    for cohort in ('all','AFTER_CUTOFF_OPEN_AND_CLOSE','PREEXISTING_OR_DELAYED_CLOSURE'):
        for side in ('all','long','short'):
            chosen=[r for r in rows if (cohort=='all' or r['cohort']==cohort) and (side=='all' or r['side']==side)]
            result.append(dict(cohort=cohort,side=side,n=len(chosen),outcomes=dict(Counter(r['outcome'] for r in chosen)),
                net=str(sum((D(r['net_pnl_usdt']) for r in chosen),D(0)))))
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_new_output_required')
    source=a.root/'research_lab/reports/v4_closed_trades_db_read_model.json'
    with source.open('rb') as f:raw=f.read(8388609)
    if len(raw)>8388608:raise ValueError('canonical_model_bound')
    original=a.root/'research_lab/reports/successor_phase_windows_20261009T225519Z.json'
    later=a.root/'research_lab/reports/successor_holdout_evidence_20261009T231354Z.json'
    originals=json.loads(original.read_bytes())['rows'];laters=json.loads(later.read_bytes())['rows']
    known={r['candidate'] for r in originals+laters}
    if len(originals)!=100 or len(laters)!=15 or len(known)!=115:raise ValueError('frozen_baseline_identity_invalid')
    model=json.loads(raw);rows=select(model,known);owners={};unknown=[]
    with closing(sqlite3.connect((a.root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        for row in rows:
            cid=row['successor_candidate_id']
            found=db.execute('SELECT state,plan_hash,payload FROM reservations WHERE candidate=?',(cid,)).fetchall()
            if len(found)!=1 or found[0][0]!='CLOSED' or found[0][1]!=row['plan_hash']:
                unknown.append(dict(candidate=cid,reason='canonical_closed_owner_mismatch'));continue
            payload=json.loads(found[0][2]);signal=payload.get('signal_plan') or {}
            if signal.get('candidate_id')!=cid or signal.get('plan_hash')!=row['plan_hash']:
                unknown.append(dict(candidate=cid,reason='immutable_signal_identity_mismatch'));continue
            owners[cid]={k:payload.get(k) for k in ('signal_plan','entry_order','exit_order','exit_orders','intent')}
    sha=lambda b:hashlib.sha256(b).hexdigest()
    report=dict(rows=rows,owners=owners,unknown=unknown,groups=summaries(rows),cutoff=CUTOFF,
        updated_at=model['updated_at'],parity=model['parity'],known_baseline_count=115,
        selection='ALL_UNSEEN_EVALUATION_ELIGIBLE_NATIVE_CLOSURES_WITH_CARRYOVERS_RETAINED',
        source_hashes=dict(model=sha(raw),original=sha(original.read_bytes()),later=sha(later.read_bytes())),
        exchange_requests=0,financial_writes=0,economic_validation=False,
        runtime_authority='NONE',execution_authority='NONE',independent_exchange_verification=False,
        implementation_sha256=sha(Path(__file__).read_bytes()))
    a.output.mkdir()
    with (a.output/'canonical_read_model.json').open('xb') as f:f.write(raw)
    with (a.output/'remainder.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','owners','parity')}))


if __name__=='__main__':main()
