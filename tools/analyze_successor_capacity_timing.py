"""Read-only exact test-owner timing; never relabel late protection as on-time."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


def preparation_timing(attempt, boundary):
    trace=attempt.get('preparation_trace') or {}
    started=trace.get('started_at_ms')
    return dict(preparation_started_after_close_ms=started-boundary if type(started) is int else None,
        preparation_stages=[dict(stage=s['stage'],duration_ms=s['duration_ms'])
            for s in trace.get('stages',[]) if isinstance(s,dict)
            and isinstance(s.get('stage'),str) and type(s.get('duration_ms')) is int])


def main():
    root = Path('/srv/ai-server/trading')
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    if args.report.resolve().parent != (root/'research_lab/reports').resolve():
        raise ValueError('exact_engineering_report_required')
    proof = json.loads(args.report.read_text())
    if (proof.get('test_kind') != 'SYNTHETIC_DEMO_ENGINEERING_ONLY'
            or not (proof.get('capacity_target')==10 or proof.get('loaded_capacity10') is True
                and type(proof.get('capacity_target')) is int and 1<=proof['capacity_target']<=9
                and len(proof.get('before_boundary',[]))+proof['capacity_target']==10)
            or proof.get('original_policy_restored_exact') is not True):
        raise ValueError('completed_restored_capacity_test_required')
    boundary = proof['boundary_ms']
    rows = []
    path = root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
    with closing(sqlite3.connect('file:'+str(path)+'?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        for attempt in proof['attempts']:
            record = db.execute('SELECT state,payload,length(payload) FROM reservations WHERE candidate=?',
                                (attempt['candidate_id'],)).fetchone()
            if not record:
                rows.append(dict(symbol=attempt['symbol'], status=attempt['status'], reason=attempt.get('reason')))
                continue
            if record[2] > 1048576:
                raise ValueError('owner_payload_bound')
            owner = json.loads(record[1])
            if not owner['signal_plan'].get('synthetic_test'):
                raise ValueError('engineering_owner_required')
            entry = owner.get('entry_order') or {}
            def offset(value):
                return value-boundary if type(value) is int and value > 0 else None
            rows.append(dict(symbol=attempt['symbol'], status=attempt['status'], ledger_state=record[0],
                **preparation_timing(attempt,boundary),
                reserved_after_close_ms=offset(owner.get('reserved_at_ms')),
                claimed_after_close_ms=offset(owner.get('submitted_at_ms')),
                exchange_entry_created_after_close_ms=offset(entry.get('time')),
                exchange_entry_update_after_close_ms=offset(entry.get('updateTime')),
                protection_verified_after_close_ms=offset(attempt.get('finished_at_ms')),
                protection_verified_within_15s=attempt['finished_at_ms'] <= boundary-1+15000,
                protection_orders=[dict(algo_id=leg.get('algoId'), kind=leg.get('orderType'),
                    created_after_close_ms=offset(leg.get('createTime')),
                    updated_after_close_ms=offset(leg.get('updateTime')))
                    for leg in owner.get('verified_protection', [])]))
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output = root/'research_lab/reports'/('successor_capacity_timing_'+stamp+'.json')
    result = dict(source_report=str(args.report), rows=rows, exchange_requests=0,
                  financial_writes=0, original_deadline_ms=15000, acceptance_unchanged=True)
    with output.open('x') as stream:
        json.dump(result, stream, indent=2)
    print(json.dumps(dict(report=str(output), **result)), flush=True)


if __name__ == '__main__':
    main()
