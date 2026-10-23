"""Freeze all unexamined canonical natural closes and their immutable owners."""
import argparse
from contextlib import closing
import hashlib,json,sqlite3
from pathlib import Path
from tools.freeze_successor_remaining_natural_closures import select,summaries


def baseline_identity(row):
    normalized=row.get('candidate');canonical=row.get('successor_candidate_id')
    if normalized and canonical and normalized!=canonical:
        raise ValueError('baseline_identity_conflict')
    identity=normalized or canonical
    if not isinstance(identity,str) or not identity:
        raise ValueError('baseline_identity_missing')
    return identity


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True)
    p.add_argument('--baselines',type=Path,nargs='+',required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    hashes={};known=set()
    for path in a.baselines:
        raw=path.read_bytes()
        if len(raw)>32*1024**2:raise ValueError('baseline_bound')
        hashes[path.name]=hashlib.sha256(raw).hexdigest()
        for r in json.loads(raw)['rows']:
            cid=baseline_identity(r)
            if cid in known:raise ValueError('baseline_duplicate')
            known.add(cid)
    source=a.root/'research_lab/reports/v4_closed_trades_db_read_model.json'
    with source.open('rb') as f:raw=f.read(8388609)
    if len(raw)>8388608:raise ValueError('model_bound')
    model=json.loads(raw);rows=select(model,known);owners={};unknown=[]
    dbpath=a.root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect(dbpath.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        for r in rows:
            cid=r['successor_candidate_id']
            found=db.execute('SELECT state,plan_hash,payload FROM reservations WHERE candidate=?',(cid,)).fetchall()
            if len(found)!=1 or found[0][0]!='CLOSED' or found[0][1]!=r['plan_hash']:
                unknown.append(dict(candidate=cid,reason='canonical_closed_owner_mismatch'));continue
            payload=json.loads(found[0][2]);signal=payload.get('signal_plan') or {}
            if signal.get('candidate_id')!=cid or signal.get('plan_hash')!=r['plan_hash']:
                unknown.append(dict(candidate=cid,reason='immutable_signal_identity_mismatch'));continue
            owners[cid]={k:payload.get(k) for k in ('signal_plan','entry_order','exit_order','exit_orders','intent')}
    result=dict(rows=rows,owners=owners,unknown=unknown,groups=summaries(rows),
                updated_at=model['updated_at'],parity=model['parity'],baseline_count=len(known),
                source_hashes=dict(model=hashlib.sha256(raw).hexdigest(),baselines=hashes),
                selection='ALL_UNSEEN_ELIGIBLE_NATIVE_CLOSURES',independent_exchange_verification=False,
                runtime_authority='NONE',execution_authority='NONE',financial_writes=0,exchange_requests=0)
    a.output.mkdir(exist_ok=False)
    (a.output/'canonical_read_model.json').write_bytes(raw)
    (a.output/'remainder.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(rows=len(rows),owners=len(owners),unknown=unknown,groups=result['groups'])))


if __name__=='__main__':main()
