"""Shared receipt-aware OI/funding capabilities; no alpha or IO.

Inputs are the source adapter contracts. Exact-grid OI uses quantity, not USD
value. Gaps cannot turn a 24-observation difference into a non-6h move. Prior
OI z-score uses the preceding 30 exact 15m slots, at least 20 defined changes;
funding uses the preceding 30 actual settlements, at least 20. These match
frozen arithmetic on complete inputs; gap handling is explicit, not parity
with the offline row-shift behavior over missing timestamps.
"""
from __future__ import annotations

import hashlib
import json
import math
import statistics
from collections import defaultdict
from typing import Any

from .cpc_source_adapter import GRID_MS, normalize_funding, normalize_oi

VERSION = 'CPCDerivativeCapabilityV1'
FUNDING_QUALITY_VERSION = 'CPCFundingQualityV1'


def _zscore(current: float | None, prior: list[float]) -> float | None:
    if current is None or len(prior) < 20:
        return None
    sigma = statistics.pstdev(prior)
    if sigma == 0:
        return None
    result = (current - statistics.mean(prior)) / sigma
    return result if math.isfinite(result) else None


def _provenance(rows: list[dict[str, Any]], event: int) -> dict[str, Any]:
    content = sorted(rows, key=lambda row: (row['timestamp'], row['source_ref']))
    ref = hashlib.sha256(json.dumps(content, sort_keys=True, allow_nan=False,
                                   separators=(',', ':')).encode()).hexdigest()
    return {'ref': ref, 'event_time_ms': event,
            'knowledge_time_ms': max(row['received_at_ms'] for row in rows),
            'quality': 'VALID', 'dependency_count': len(rows)}


def build_derivative_features(oi_rows: list[dict], funding_rows: list[dict], *,
                              decision_time: int, as_of_ms: int) -> dict[str, Any]:
    """Compute per-symbol scalar capabilities, not cross-sectional ranks.

    None means unavailable, never zero. Source refs prove which supplied
    observations were used; callers must verify storage chains/authenticity.
    No fallback to an older feature when the latest sample is unmeasurable.
    """
    oi = normalize_oi(oi_rows, decision_time=decision_time, as_of_ms=as_of_ms)
    funding = normalize_funding(funding_rows, decision_time=decision_time, as_of_ms=as_of_ms)
    result = {'version': VERSION, 'decision_time': decision_time, 'as_of_ms': as_of_ms,
              'rows': [], 'diagnostics': {'oi': oi['diagnostics'], 'funding': funding['diagnostics']},
              'reasons': sorted(set(oi['reasons'] + funding['reasons']))}
    if result['reasons']:
        return result
    oi_by, funding_by = defaultdict(list), defaultdict(list)
    for row in oi['rows']:
        oi_by[row['symbol']].append(row)
    for row in funding['rows']:
        funding_by[row['symbol']].append(row)
    oi_rejected, funding_rejected = defaultdict(list), defaultdict(list)
    for row in oi['rejected_keys']:
        oi_rejected[row['symbol']].append(row['timestamp'])
    for row in funding['rejected_keys']:
        funding_rejected[row['symbol']].append(row['timestamp'])
    for symbol in sorted(set(oi_by) | set(funding_by) | set(oi_rejected) | set(funding_rejected)):
        item = {'symbol': symbol, 'oi_change_6h': None, 'oi_change_6h_z30': None,
                'oi_regular_6h': False, 'oi_asof_age_ms': None, 'oi_prior_defined_count': None,
                'funding_z30': None, 'funding_rate_current': None,
                'funding_quality': 'MISSING', 'funding_quality_version': FUNDING_QUALITY_VERSION,
                'funding_prior_defined_count': None, 'funding_asof_age_ms': None,
                'source_refs': {}, 'quality_codes': []}
        samples = oi_by[symbol]
        if oi_rejected[symbol] and (not samples or max(oi_rejected[symbol]) >= samples[-1]['timestamp']):
            samples = []
            item['quality_codes'].append('OI_LATEST_REJECTED')
        if samples:
            latest = samples[-1]['timestamp']
            selected = {row['timestamp']: row for row in samples
                        if row['timestamp'] >= latest - 54 * GRID_MS}
            def change_at(time: int) -> float | None:
                if time not in selected or time - 24 * GRID_MS not in selected:
                    return None
                return math.log(selected[time]['open_interest']) - math.log(selected[time-24*GRID_MS]['open_interest'])
            current = change_at(latest)
            prior = [value for offset in range(1, 31)
                     if (value := change_at(latest-offset*GRID_MS)) is not None]
            item.update(oi_change_6h=current, oi_change_6h_z30=_zscore(current, prior),
                        oi_regular_6h=all(latest-offset*GRID_MS in selected for offset in range(25)),
                        oi_asof_age_ms=decision_time-latest,
                        oi_prior_defined_count=len(prior))
            item['source_refs']['open_interest'] = _provenance(list(selected.values()), latest)
        else:
            item['quality_codes'].append('OI_MISSING')
        if item['oi_change_6h_z30'] is None:
            item['quality_codes'].append('OI_Z_UNAVAILABLE_WARMUP_OR_NO_VARIATION')
        if not item['oi_regular_6h']:
            item['quality_codes'].append('OI_6H_GAP')
        samples = funding_by[symbol][-31:]
        if funding_rejected[symbol] and (not samples or max(funding_rejected[symbol]) >= samples[-1]['timestamp']):
            samples = []
            item['funding_quality'] = 'LATEST_REJECTED'
            item['quality_codes'].append('FUNDING_LATEST_REJECTED')
        if samples:
            current = samples[-1]['funding_rate']
            prior = [row['funding_rate'] for row in samples[:-1]]
            item['funding_rate_current'] = current
            item['funding_prior_defined_count'] = len(prior)
            if len(prior) < 20:
                item['funding_quality'] = 'INSUFFICIENT_HISTORY'
            elif statistics.pstdev(prior) == 0 and current == prior[-1]:
                # The raw z-score is mathematically undefined.  Preserve that
                # null and let the decision contract normalize only this
                # explicitly proven state to a neutral signal.
                item['funding_quality'] = 'NO_VARIATION'
            elif statistics.pstdev(prior) == 0:
                # A changed current settlement against a flat baseline is not
                # neutral.  Its standardized magnitude is undefined, so keep
                # it unavailable instead of silently passing it.
                item['funding_quality'] = 'ZERO_VARIANCE_BREAK'
            else:
                item['funding_z30'] = _zscore(current, prior)
                item['funding_quality'] = (
                    'DEFINED' if item['funding_z30'] is not None else 'INVALID_MATH')
            item['funding_asof_age_ms'] = decision_time-samples[-1]['timestamp']
            item['source_refs']['funding'] = _provenance(samples, samples[-1]['timestamp'])
        elif item['funding_quality'] != 'LATEST_REJECTED':
            item['quality_codes'].append('FUNDING_MISSING')
        if item['funding_z30'] is None:
            item['quality_codes'].append('FUNDING_Z_UNAVAILABLE_WARMUP_OR_NO_VARIATION')
        if item['funding_quality'] != 'DEFINED':
            item['quality_codes'].append(f"FUNDING_{item['funding_quality']}")
        result['rows'].append(item)
    return result
