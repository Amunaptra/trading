"""Read only the missing prefix preceding a certified tail, anchored at its end."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
from research_lab.cpc_successor_v1.signal_plan_v2 import candidate_identity


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def main():
    packet=json.loads((STAGE/'successor_one_first_leg_decision_20261013_v1.json').read_bytes())
    span=packet['spans'][0];path=Path(span['path']);end=span['start']
    if not 0<end<34*1024**2:raise ValueError('missing_prefix_bound')
    rows=[];previous=None;first=None;count=0;digest=hashlib.sha256();position=0
    with path.open('rb') as stream:
        while position<end:
            line=stream.readline(min(1000001,end-position));position+=len(line);digest.update(line)
            if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('complete_row_required')
            event=json.loads(line);record=event.pop('record_sha256')
            if hashlib.sha256(canonical(event)).hexdigest()!=record:raise ValueError('record_sha')
            if previous is None:first=event['previous_record_sha256']
            elif previous!=event['previous_record_sha256']:raise ValueError('chain')
            previous=record;count+=1
            if event['kind']=='PATTERN_EVALUATION' and event['symbol']=='ONEUSDT':
                rows.append(dict(record_sha256=record,event=event))
    if previous!=packet['first_predecessor']:raise ValueError('known_tail_predecessor_anchor')
    selected=[r for r in rows if r['event']['close_time']==1791839099999]
    if len(selected)!=1:raise ValueError('first_hourly_cross_original_required')
    cid=candidate_identity('ONEUSDT','short',1791839099999)
    ledger=ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True) as db:
        found=db.execute('SELECT payload FROM reservations WHERE candidate=?',(cid,)).fetchone()
    reservation=json.loads(found[0]) if found else None
    result=dict(rows=rows,exact_first_hourly_cross=selected[0],candidate_identity=cid,
        current_reservation=reservation,reservation_absence_not_full_history_proof=reservation is None,
        prefix=dict(path=str(path),start=0,end=end,sha256=digest.hexdigest(),records=count),
        terminal_known_predecessor_verified=True,first_predecessor=first,genesis_verified=False,
        market_requests=0,financial_writes=0)
    target=STAGE/'successor_one_initial_hour_cross_20261013_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    for row in rows:
        e=row['event'];r=e['results']['short']
        print(json.dumps(dict(close=e['close_time'],status=r['status'],reasons=r['reason_codes'],
                              admission=e.get('market_admission'))))
    print(json.dumps(dict(candidate=cid,current_reservation_status=reservation.get('status') if reservation else None)))


if __name__=='__main__':main()
