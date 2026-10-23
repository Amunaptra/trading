from __future__ import annotations

import pandas as pd

from research_lab.validation_harness.trend_continuation_pullback_v1.candidate_replay import (
    generate_symbol_replays,
    prepare_1h,
)
from research_lab.validation_harness.common.strategy import Candidate


class TrendContinuationPullbackStrategy:
    """Parity plugin: wraps the sealed trend-continuation candidate logic as a Strategy.

    Reuses generate_symbol_replays (no reimplementation -> no divergence). Returns only the
    entry-side Candidate; the runner re-runs replay_outcome (Task-1 parity) so
    generic-runner output == direct-harness output.
    """

    strategy_id = "trend_continuation_pullback_v1"
    seal_id = "trend_continuation_pullback_v1_v2"

    def generate_candidates(
        self,
        symbol: str,
        bars_by_tf: dict[str, pd.DataFrame],
        regimes: pd.DataFrame,
    ) -> list[Candidate]:
        raw_1h = bars_by_tf["1h"]
        raw_4h = bars_by_tf["4h"]
        replays, _exclusions = generate_symbol_replays(symbol, raw_1h, raw_4h, regimes)
        prepared = prepare_1h(raw_1h)
        opens = prepared["open_time"].to_numpy(dtype="int64")
        idx_by_time = {int(t): i for i, t in enumerate(opens)}
        out: list[Candidate] = []
        for r in replays:
            entry_time = int(r["entry_time"])
            if entry_time not in idx_by_time:
                continue
            out.append(
                Candidate(
                    symbol=str(r["symbol"]),
                    side=str(r["side"]),
                    decision_time=int(r["decision_time"]),
                    entry_time=entry_time,
                    entry_index=idx_by_time[entry_time],
                    entry_price=float(r["entry_ref_price"]),
                    stop_price=float(r["stop_price"]),
                    risk_r=float(r["risk_r_price"]),
                    split=str(r["split"]),
                    market_regime=str(r["market_regime"]),
                    opportunity_id=str(r["opportunity_id"]),
                )
            )
        return out
