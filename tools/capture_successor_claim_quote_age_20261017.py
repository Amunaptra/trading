"""Read existing attempt clocks for the frozen357 owners; no new market reads."""
from collections import Counter
from contextlib import closing
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT=Path('/mnt/SlotEng/Project/trading')
SNAPSHOT=Path('/tmp/successor_impulse_origin_20261010/successor_current_loss_delta_20261017_v1.json')
TARGET=Path('/tmp/successor_claim_quote_age_20261017_v1.json')


def main():
    if TARGET.exists():raise ValueError('new_output_required')
    raw=SNAPSHOT.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='d33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f':
        raise ValueError('snapshot_pin')
    snapshot=json.loads(raw)
    if len(snapshot['new_rows'])!=357:raise ValueError('whole357_required')
    path=ROOT/'execution_layer_v4/runtime/successor_attempts_v2.sqlite3'
    rows=[]
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=2)) as db:
        db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        for trade in snapshot['new_rows']:
            cid=trade['successor_candidate_id'];owner=snapshot['new_owners'][cid]
            found=db.execute('SELECT payload FROM attempts WHERE candidate=?',(cid,)).fetchone()
            if found and len(found[0].encode())>65536:raise ValueError('attempt_bound')
            attempt=json.loads(found[0]) if found else {}
            quote=attempt.get('preparation_trace',{}).get('quote') or {}
            binding=owner['binding'];claim=owner.get('submitted_at_ms')
            transport=quote.get('transport','UNKNOWN');observed=quote.get('observed_at_ms')
            valid=transport=='DEMO_WEBSOCKET' and type(observed)is int and type(claim)is int
            rows.append(dict(candidate=cid,symbol=trade['symbol'],side=trade['side'],outcome=trade['outcome'],
                net_pnl_usdt=str(trade['net_pnl_usdt']),transport=transport,
                quote_observed_at_ms=observed,quote_age_at_prepare_ms=quote.get('age_ms'),
                binding_prepared_at_ms=binding['prepared_at_ms'],claim_started_at_ms=claim,
                price_age_at_claim_ms=claim-observed if valid else None,
                binding_age_at_claim_ms=claim-binding['prepared_at_ms'] if type(claim)is int else None,
                quote_clock_quality='EXCHANGE_CLOCK_RECORDED' if valid else 'UNKNOWN_LEGACY_REST_OR_MISSING',
                attempted_status=attempt.get('status')))
        db.rollback()
    known=[r for r in rows if r['price_age_at_claim_ms'] is not None]
    violations=[r for r in known if r['price_age_at_claim_ms']>2000]
    result=dict(snapshot_sha256=hashlib.sha256(raw).hexdigest(),rows=rows,count=len(rows),
        known_exchange_clock_count=len(known),unknown_count=len(rows)-len(known),
        transports=dict(Counter(r['transport'] for r in rows)),
        quote_age_over2000_at_recorded_claim=len(violations),violations=violations,
        max_known_quote_age_ms=max((r['price_age_at_claim_ms'] for r in known),default=None),
        actual_post_invocation_clock='NOT_ARCHIVED_HERE',stop_causation='NOT_ESTABLISHED',
        exchange_requests=0,runtime_changes=0,financial_writes=0)
    with TARGET.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','violations')},sort_keys=True))


if __name__=='__main__':main()
