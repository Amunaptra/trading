"""One-shot admission replay of a saved real source probe; zero network IO.

This is NOT a new live observation, fill simulation or continuous service.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .entry_admission_v2 import AdmissionBounds, ClosedBarAdmission, evaluate_closed_work
from .run_entry_market_probe_v2 import _context
from .run_structure_sweep import _atomic_json
from .worker_runtime import WriterLock


def replay(root, payload):
    if payload.get('schema_version') != 'CPCSuccessorEntryMarketLiveProbeV2' or (
            payload.get('status') != 'SOURCE_AND_MARKET_CAPTURED'):
        raise ValueError('admission_probe_source_not_completed')
    if any(payload.get(key) != 'NONE' for key in ('runtime_authority', 'execution_authority')) or (
            payload.get('exchange_writes') != 0 or payload.get('eligible_for_execution') is not False):
        raise ValueError('admission_probe_source_authority_invalid')
    policy = json.loads((root/'research_lab/config/cpc_successor_entry_window_v2.json').read_text())
    policy_hash = hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
    if policy_hash != payload['policy_sha256']:
        raise ValueError('admission_probe_policy_drift')
    symbol, decision = payload['symbol'], payload['decision_time']
    structures, barriers = _context(root, symbol, decision, payload['context_receipt_cutoff_ms'])
    if structures != payload['structures']:
        raise ValueError('admission_probe_context_drift')
    history = [row for row in payload['source_receipts']
               if row['receipt_origin'] == 'REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT']
    live = payload['live_closed_receipt']
    if live['receipt_origin'] != 'LIVE_WS_CLOSED_EVENT' or live not in payload['source_receipts']:
        raise ValueError('admission_probe_live_source_missing')
    bounds = AdmissionBounds(max_close_delay_ms=payload['max_close_delay_ms'])
    core = ClosedBarAdmission([symbol], bounds)
    core.seed(symbol, history, as_of_ms=max(row['received_at_ms'] for row in history))
    before = core.snapshot()
    ingested = core.ingest(live, as_of_ms=live['received_at_ms'])
    work = core.take_batch(as_of_ms=payload['completed_at_ms'])
    if len(work) != 1 or work[0]['status'] != 'CLOSED_BAR_WORK_READY':
        raise ValueError('admission_probe_saved_close_not_ready')
    rows = evaluate_closed_work(work[0], structures=structures, barriers=barriers,
        policy=policy, as_of_ms=payload['completed_at_ms'], max_close_delay_ms=bounds.max_close_delay_ms)
    expected = {side: payload['joins'][side]['entry']['status'] for side in ('long', 'short')}
    if {side: row['status'] for side, row in rows.items()} != expected:
        raise ValueError('admission_probe_pattern_result_drift')
    return dict(schema_version='CPCSuccessorAdmissionReplayProbeV2', status='SAVED_SOURCE_REPLAY_VERIFIED',
        evidence_role='RECORDED_RECEIPT_REPLAY_NOT_NEW_LIVE_OBSERVATION',
        runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False,
        economic_validation=False, exchange_writes=0, exchange_requests=0,
        symbol=symbol, policy_sha256=policy_hash, decision_time=decision,
        recorded_close_time=live['close_time'], recorded_received_at_ms=live['received_at_ms'],
        recorded_evaluation_at_ms=payload['completed_at_ms'], bootstrap_snapshot=before,
        ingest_result=ingested, final_snapshot=core.snapshot(), pattern_results=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    runtime = (root/'research_lab/runtime').resolve()
    source, output = args.input.resolve(), args.output.resolve()
    if source.parent != runtime or not source.name.startswith('cpc_successor_entry_market_probe_v2_'):
        raise ValueError('admission_probe_input_path_invalid')
    if output.parent != runtime or not output.name.startswith('cpc_successor_entry_admission_probe_v2_'):
        raise ValueError('admission_probe_output_path_invalid')
    if source.stat().st_size > 1000000:
        raise ValueError('admission_probe_input_resource_bound')
    with WriterLock(runtime/'cpc_successor_entry_admission_probe_v2.lock'):
        if output.exists():
            raise ValueError('admission_probe_output_already_exists')
        raw = source.read_bytes()
        report = replay(root, json.loads(raw))
        report.update(source_path=str(source.relative_to(root)), source_sha256=hashlib.sha256(raw).hexdigest())
        _atomic_json(output, report)
    print(json.dumps({key: report[key] for key in ('status', 'evidence_role', 'symbol',
        'exchange_requests', 'exchange_writes')}, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
