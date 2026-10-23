"""Read-only bounded cold proof + fresh runtime/Docker inspection on .197."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess

from tools.deploy_coverage_feed_v2_20261002 import ROOT, protected, sha


def percentile(values, fraction):
    return sorted(values)[min(len(values)-1, max(0, math.ceil(len(values)*fraction)-1))] if values else None


def audit_proof(lake, started):
    previous = None
    rows = size = 0
    closed, evaluations = {}, {}
    history_starts = []
    kinds, market_states, decision_reasons = Counter(), Counter(), Counter()
    for path in sorted(lake.glob('date=*/segment=*.jsonl')):
        if path.stat().st_size > 67108864 or size+path.stat().st_size > 33554432:
            raise ValueError('coverage_verification_scan_bound')
        with path.open('rb') as stream:
            while True:
                raw = stream.readline(1000001)
                if not raw:
                    break
                if len(raw) > 1000000 or not raw.endswith(b'\n'):
                    raise ValueError('coverage_verification_incomplete_row_retry_after_writer_commit')
                row = json.loads(raw)
                claimed = row.pop('record_sha256')
                actual = hashlib.sha256(json.dumps(row, sort_keys=True, separators=(',', ':'),
                    ensure_ascii=False, allow_nan=False).encode()).hexdigest()
                if claimed != actual or row['previous_record_sha256'] != previous:
                    raise ValueError('coverage_verification_hash_chain_invalid')
                previous = claimed
                rows += 1
                size += len(raw)
                if row['recorded_at_ms'] < started:
                    continue
                kinds[row['kind']] += 1
                if row['kind'] == 'LIVE_CLOSED_RECEIPT':
                    receipt = row['receipt']
                    if receipt['receipt_origin'] != 'LIVE_WS_CLOSED_EVENT':
                        raise ValueError('coverage_verification_not_actual_ws_receipt')
                    closed[(receipt['symbol'], receipt['close_time'])] = receipt
                elif row['kind'] == 'PATTERN_EVALUATION':
                    evaluations[(row['symbol'], row['close_time'])] = row
                    for side, result in row.get('results', {}).items():
                        for reason in result.get('reason_codes', []):
                            decision_reasons[side+':'+result['status']+':'+reason] += 1
                elif row['kind'] == 'REST_HISTORY_OBSERVATION':
                    history_starts.append(row['requested_at_ms'])
                elif row['kind'] == 'MARKET_JOB_RESULT':
                    market_states[row['result']['status']] += 1
    after_close, receive, processing = [], [], []
    cohorts = {}
    for identity, row in evaluations.items():
        if identity not in closed:
            raise ValueError('coverage_verification_evaluation_without_ws_receipt')
        receipt = closed[identity]
        cohorts.setdefault(str(identity[1]), set()).add(identity[0])
        after_close.append(row['evaluated_at_ms']-identity[1])
        receive.append(receipt['received_at_ms']-identity[1])
        processing.append(row['evaluated_at_ms']-receipt['received_at_ms'])
    return dict(verified_rows=rows, bytes=size, last_hash=previous,
        receipt_count=len(closed), evaluation_count=len(evaluations),
        evaluated_symbols=sorted({key[0] for key in evaluations}),
        close_cohort_symbol_counts={k: len(v) for k, v in cohorts.items()},
        close_to_evaluation_ms=dict(p95=percentile(after_close, .95), maximum=max(after_close, default=None)),
        close_to_receipt_ms=dict(p95=percentile(receive, .95), maximum=max(receive, default=None)),
        receipt_to_evaluation_ms=dict(p95=percentile(processing, .95), maximum=max(processing, default=None)),
        # Failed GET rows have no request-start timestamp. Do not claim that a
        # successful-response-only metric proves the total request rate.
        max_successful_history_starts_in_rolling_minute=max((sum(t <= x < t+60000 for x in history_starts)
            for t in history_starts), default=0), kinds=dict(kinds), market_results=dict(market_states),
        decision_reasons=dict(decision_reasons),
        history_rate_evidence='SUCCESSFUL_GET_STARTS_ONLY_NOT_ALL_ATTEMPTS')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backup', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.backup.resolve().parent != (ROOT/'backups').resolve():
        raise ValueError('coverage_verifier_exact_backup_required')
    before = json.loads((args.backup/'before.json').read_text())
    assert protected() == before['protected'], 'protected_service_drift'
    assert all(sha(ROOT/p) == v for p, v in before['sealed'].items()), 'sealed_dependency_drift'
    path = ROOT/'research_lab/runtime/entry_v2_coverage/status.json'
    assert path.stat().st_size <= 1048576
    status = json.loads(path.read_bytes())
    at = int(datetime.now(timezone.utc).timestamp()*1000)
    assert 0 <= at-status['generated_at_ms'] < 20000
    assert status['schema_version'] == 'CPCSuccessorCoverageStatusV2'
    assert status['orders_enabled'] is False and status['execution_authority'] == 'NONE'
    assert len(status['symbols']) == 32
    name = 'ix-trading-entry-v2-feed-1'
    container = json.loads(subprocess.check_output(['docker', 'inspect', name]))[0]
    hc = container['HostConfig']
    assert hc['Memory'] == 536870912 and hc['NanoCpus'] == 1000000000 and hc['PidsLimit'] == 64
    assert hc['ReadonlyRootfs'] is True
    writes = {m['Destination'] for m in container['Mounts'] if m['RW']}
    assert writes == {'/srv/ai-server/trading/research_lab/runtime/entry_v2_coverage',
                      '/srv/ai-server/trading/data_lake/cpc_successor/entry_v2_coverage'}
    audit = audit_proof(ROOT/'data_lake/cpc_successor/entry_v2_coverage', status['started_at_ms'])
    assert audit['max_successful_history_starts_in_rolling_minute'] <= 12
    proof = dict(schema_version='CPCSuccessorCoverageLiveProofV2',
        verified_at_utc=datetime.now(timezone.utc).isoformat(), backup=str(args.backup.relative_to(ROOT)),
        snapshot=status, audit=audit, protected_unchanged=True, sealed_unchanged=True,
        docker=dict(started=container['State']['StartedAt'], restart=container['RestartCount'],
            oom=container['State']['OOMKilled'], health=container['State'].get('Health', {}).get('Status'),
            limits=dict(memory_bytes=hc['Memory'], cpus=1, pids=hc['PidsLimit']),
            stats=subprocess.check_output(['docker', 'stats', '--no-stream', name, '--format',
                '{{.MemUsage}} {{.CPUPerc}}'], text=True).strip()),
        economic_validation=False, exchange_writes=0,
        limitation='Actual closed-feed coverage evidence, NOT strategy profit or V4 execution')
    if args.out.exists() or args.out.resolve().parent != (ROOT/'research_lab/reports').resolve():
        raise ValueError('coverage_verifier_unique_report_required')
    args.out.write_text(json.dumps(proof, indent=2))
    print(json.dumps({k: v for k, v in proof.items() if k != 'snapshot'}, indent=2))
    print(json.dumps({k: status[k] for k in ('health_state', 'health_reasons', 'counters',
        'missing_current_closed_symbols', 'missing_context_symbols', 'context_errors', 'audit')}, indent=2))


if __name__ == '__main__':
    main()
