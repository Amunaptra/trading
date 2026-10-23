"""Pure statistics helpers shared by the CPC EXPLOSION V2 experiment matrix.

No I/O, no exchange, no HTTP, no socket dependency. Every function here takes
already-computed numbers and returns numbers; it never reads a ledger or
writes a file. Extracted (behaviour-preserving) from
`research_lab/scripts/analyze_cpc_explosion_target_paths_v1.py` so the
one-off audit script and the routine experiment matrix use one
implementation instead of two that could silently diverge.
"""
from __future__ import annotations

import hashlib
import math
import random
import statistics
from collections import defaultdict
from typing import Iterable


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> list[float] | None:
    """95% Wilson score interval for a binomial rate. z defaults to 1.96 (95%)."""
    if total <= 0:
        return None
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total) / denominator
    return [center - margin, center + margin]


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] * (upper - position) + ordered[upper] * (position - lower)


def deterministic_seed(*parts: str) -> int:
    """A stable, reproducible RNG seed derived only from the given parts.

    Same parts always produce the same seed (so a repeated run over the same
    frozen data reproduces an identical bootstrap interval); different parts
    (a different candidate/config/role/direction) never share a seed.
    """
    digest = hashlib.sha256(":".join(parts).encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def clustered_bootstrap(
    rows: Iterable[tuple[int, float]], *, resamples: int, seed_parts: tuple[str, ...]
) -> list[float] | None:
    """Decision-boundary-clustered bootstrap 95% interval over (boundary, value) rows.

    Resamples whole boundaries with replacement (not individual rows), because
    rows sharing a boundary are not independent samples. Requires at least two
    distinct boundaries; otherwise returns None (undefined interval).
    """
    groups: dict[int, list[float]] = defaultdict(list)
    for boundary, value in rows:
        groups[boundary].append(value)
    keys = sorted(groups)
    if len(keys) < 2:
        return None
    rng = random.Random(deterministic_seed(*seed_parts))
    means: list[float] = []
    for _ in range(resamples):
        sample: list[float] = []
        for _ in keys:
            sample.extend(groups[rng.choice(keys)])
        if sample:
            means.append(statistics.fmean(sample))
    if not means:
        return None
    return [percentile(means, 0.025), percentile(means, 0.975)]


def time_blocks_six(rows: Iterable[tuple[int, float]]) -> list[dict]:
    """Split (boundary, value) rows into exactly six chronological blocks.

    Blocks are an equal-count partition over distinct sorted boundaries (not
    over raw rows, so a boundary with many rows cannot dominate a block).
    Always returns exactly six block dicts; a block with no boundaries in its
    slice has `n=0` and `mean_r=None` so an incomplete partition is visible
    rather than silently shrinking to fewer than six blocks.
    """
    groups: dict[int, list[float]] = defaultdict(list)
    for boundary, value in rows:
        groups[boundary].append(value)
    boundaries = sorted(groups)
    count = 6
    blocks: list[dict] = []
    for block in range(count):
        start = math.floor(len(boundaries) * block / count)
        end = math.floor(len(boundaries) * (block + 1) / count)
        block_boundaries = boundaries[start:end]
        values = [value for boundary in block_boundaries for value in groups[boundary]]
        blocks.append({
            "block": block + 1,
            "start_ms": block_boundaries[0] if block_boundaries else None,
            "end_ms": block_boundaries[-1] if block_boundaries else None,
            "boundaries": len(block_boundaries),
            "n": len(values),
            "mean_r": statistics.fmean(values) if values else None,
        })
    return blocks
