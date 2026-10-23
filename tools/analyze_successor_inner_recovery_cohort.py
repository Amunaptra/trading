"""All retained committed receipt births; no payoff labels or economic promotion."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from tools.observe_successor_inner_recovery import create,advance,checkpoint,restore,digest

ARCHIVE_SHA='a4d35e7f12be630e4c9c41488937fa766179944be8effdf192b3be50c157b433'


def archive_digest(value):
    # Archive producer's UTF-8 canonical contract, distinct from owner checkpoint.
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def analyze(archive):
    if archive['unavailable'] or len(archive['histories'])!=522 or not archive['proof']['terminal_head_verified']:
        raise ValueError('full_retained_archive_required')
    body={k:v for k,v in archive.items() if k not in ('archive_sha256','seed_file_sha256')}
    if archive_digest(body)!=archive['archive_sha256']:raise ValueError('archive_body_identity')
    records=[];ends={};births={};updates={};receipts=0;restored=0
    for symbol,rows in sorted(archive['histories'].items()):
        owner=create(symbol)
        for raw in rows:
            if raw['symbol']!=symbol or raw['receipt_origin']!='LIVE_WS_CLOSED_EVENT':raise ValueError('receipt_identity')
            owner=advance(owner,raw,as_of_ms=raw['received_at_ms']);receipts+=1
            for record in owner.records:
                record=dict(symbol=symbol,**record);records.append(record)
                if record['kind']=='EVENT_BIRTH':
                    eid=record['event']['event_id']
                    if eid in births:raise ValueError('duplicate_birth')
                    births[eid]=record;updates[eid]=record['event']
                elif record['kind']=='EVENT_PHASE':
                    eid=record['event']['event_id']
                    if eid not in births:raise ValueError('orphan_event_phase')
                    old=updates[eid];new=record['event']
                    for key in ('event_id','symbol','side','turns','inner','stop','target','born_at'):
                        if old[key]!=new[key]:raise ValueError('birth_seal_changed')
                    updates[eid]=new
        wire=json.loads(json.dumps(checkpoint(owner)))
        recovered=restore(wire,as_of_ms=owner.last_received_at)
        if digest(checkpoint(owner))!=digest(checkpoint(recovered)):raise ValueError('checkpoint_roundtrip')
        restored+=1;ends[symbol]=wire
    if receipts!=45414:raise ValueError('full_receipt_population')
    entries=[]
    for eid,birth in births.items():
        latest=updates[eid];phase=latest['phase']
        entries.append(dict(event_id=eid,birth=birth,latest=latest,
            end_state='CENSORED_PENDING_AT_ARCHIVE_END' if phase=='PENDING_INNER_RECOVERY' else phase))
    entries.sort(key=lambda r:(r['birth']['event']['born_at'],r['birth']['symbol'],r['event_id']))
    return dict(receipts=receipts,symbols=len(ends),events=entries,records=records,end_owners=ends,
        births=len(births),end_states=dict(Counter(r['end_state'] for r in entries)),
        sides=dict(Counter(r['birth']['event']['side'] for r in entries)),
        record_kinds=dict(Counter(r['kind'] for r in records)),checkpoint_roundtrips=restored,
        initial_history='NO_WARMSTART_BEFORE_FIRST_RETAINED_RECEIPT',head_proof_reused=True,new_raw_journal_verified=False,
        economic_validation=False,payoffs_calculated=False,runtime_authority='NONE',financial_writes=0,exchange_requests=0)


def main():
    p=argparse.ArgumentParser()
    for key in ('archive','contract','output'):p.add_argument('--'+key,type=Path,required=True)
    args=p.parse_args()
    if args.archive.stat().st_size>96*1024**2:raise ValueError('archive_size')
    raw=args.archive.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ARCHIVE_SHA:raise ValueError('frozen_archive_pin')
    result=analyze(json.loads(raw));result.update(archive_sha256=ARCHIVE_SHA,
        contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('events','records','end_owners')}))


if __name__=='__main__':main()
