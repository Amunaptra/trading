"""Credential-free, read-only canonical 1h context reader shared by V2 probes/feed."""
import json

from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars
from .causal_structure import MINIMUM_1H_BARS, HOUR_MS, build_causal_structures
from .source_bridge import BRIDGE_VERSION
from .entry_window_v2 import confirmed_barriers


def capture_closed_context(root, symbol, decision, at):
    with SharedPublicStore(root, readonly=True) as store:
        rows = [json.loads(r[0]) for r in store.db.execute(
            "SELECT payload FROM observations WHERE kind='klines' AND symbol=? "
            "AND event>=? AND event<=? AND json_extract(payload,'$.received_at_ms')<=? "
            "ORDER BY event,ref", (symbol, decision-(MINIMUM_1H_BARS-1)*HOUR_MS, decision, at))]
    bars, conflicts = _bars(rows, symbol, decision, at)
    if conflicts or len(bars) != MINIMUM_1H_BARS:
        raise ValueError('canonical_1h_context_missing_or_conflicting')
    structures = build_causal_structures(symbol=symbol, decision_time=decision, closed_1h_bars=bars)
    for structure in structures.values():
        structure['source_bridge'] = dict(bridge_version=BRIDGE_VERSION,
            raw_observation_count=len(rows), canonical_bar_count=len(bars),
            required_bar_count=len(bars), conflict_count=len(conflicts), as_of_ms=at,
            canonicalizer='CPCFeatureSnapshotV1._bars')
    if any(s['status'] == 'UNAVAILABLE' for s in structures.values()):
        raise ValueError('causal_context_unavailable')
    return structures, {side:confirmed_barriers(bars,decision,side) for side in structures}
