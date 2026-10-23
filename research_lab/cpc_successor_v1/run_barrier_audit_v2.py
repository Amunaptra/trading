"""Replay barrier hypotheses against frozen V2 geometry, with zero HTTP calls."""
import argparse
import hashlib
import json
from pathlib import Path

from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars
from .barrier_inventory_v2 import build_inventory, compare_room
from .run_structure_sweep import _atomic_json


def run(root, frozen_probe):
    original = frozen_probe.read_bytes()
    probe = json.loads(original)
    if probe.get('schema_version') != 'CPCSuccessorEntryWindowProbeV2':
        raise ValueError('probe_schema_invalid')
    if (probe.get('runtime_authority') != 'NONE' or probe.get('execution_authority') != 'NONE'
            or probe.get('eligible_for_execution') is not False):
        raise ValueError('probe_authority_invalid')
    symbol, side, decision, cutoff = (probe[k] for k in ('symbol', 'side', 'decision_time', 'context_asof_ms'))
    if cutoff != decision+120000:
        raise ValueError('context_receipt_cutoff_mismatch')
    with SharedPublicStore(root, readonly=True) as store:
        raw = [json.loads(r[0]) for r in store.db.execute(
            "SELECT payload FROM observations WHERE kind='klines' AND symbol=? AND event<=? "
            "AND event>=? AND json_extract(payload,'$.received_at_ms')<=? ORDER BY event,ref",
            (symbol, decision, decision-1599*3600000, cutoff))]
    bars, conflicts = _bars(raw, symbol, decision, cutoff)
    if conflicts or len(bars) != 1600:
        raise ValueError('canonical_history_unavailable_or_conflicting')
    inventory = build_inventory(bars, decision, side)
    policy = json.loads((root/'research_lab/config/cpc_successor_entry_window_v2.json').read_text())
    comparisons = []
    for row in probe['timeline']:
        if not row.get('pattern_observed'):
            continue
        if row['symbol'] != symbol or row['side'] != side or row['decision_time'] != decision:
            raise ValueError('frozen_geometry_identity_mismatch')
        result = compare_room(inventory, side=side, reference=row['signal_reference'],
                              risk_distance=row['risk_distance'], context_time=decision,
                              as_of_ms=row['as_of_ms'], minimum_room_r=policy['min_remaining_target_space_r'])
        baseline = result['ALL_CONFIRMED_LEGACY']
        if (baseline['remaining_target_space_r'] != row['remaining_target_space_r']
                or (baseline['nearest_barrier']['price'] if baseline['nearest_barrier'] else None) != row['barrier_price']):
            raise ValueError('original_probe_barrier_not_reproduced')
        comparisons.append(result)
    return {'schema_version': 'CPCSuccessorBarrierAuditV2', 'symbol': symbol, 'side': side,
            'decision_time': decision, 'context_asof_ms': cutoff,
            'frozen_probe_sha256': hashlib.sha256(original).hexdigest(),
            'frozen_1h_input_sha256': hashlib.sha256(json.dumps(bars, sort_keys=True).encode()).hexdigest(),
            'original_geometry_changed': False, 'canonical_history_count': len(bars),
            'runtime_authority': 'NONE', 'execution_authority': 'NONE',
            'eligible_for_execution': False, 'economic_validation': False,
            'additional_exchange_requests': 0, 'exchange_writes': 0,
            'inventory': inventory, 'comparisons': comparisons,
            'next_step': 'Revisited barrier roles and timely 5m/cost admission remain unvalidated; no live gate change.'}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--project-root', type=Path, default=Path(__file__).resolve().parents[2])
    p.add_argument('--input', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    if args.input.resolve() == args.output.resolve() or args.output.exists():
        raise ValueError('preserve_existing_evidence_use_new_output')
    report = run(args.project_root.resolve(), args.input)
    _atomic_json(args.output, report)
    print(json.dumps({k:v for k,v in report.items() if k != 'inventory'}, indent=2))
