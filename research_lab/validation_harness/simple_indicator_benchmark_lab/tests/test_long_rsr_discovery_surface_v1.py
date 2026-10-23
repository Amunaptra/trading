from __future__ import annotations

import pandas as pd

from research_lab.validation_harness.simple_indicator_benchmark_lab.run_long_rsr_discovery_surface_v1 import (
    Trial,
    _evidence_grade,
    _replay_one,
    build_cost_views_indexed,
    trial_grid,
)
from research_lab.validation_harness.simple_indicator_benchmark_lab.cost_views import build_cost_views


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"open_time": 0, "close_time": 1, "open": 100, "high": 101, "low": 99, "close": 100, "vol.atr.1h.14": 2},
            {"open_time": 2, "close_time": 3, "open": 100, "high": 100, "low": 90, "close": 92, "vol.atr.1h.14": 2},
            {"open_time": 4, "close_time": 5, "open": 92, "high": 101, "low": 91, "close": 99, "vol.atr.1h.14": 2},
        ]
    )


def test_grid_is_complete_and_unique() -> None:
    grid = trial_grid()
    assert len(grid) == 144
    assert len({trial.trial_id for trial in grid}) == 144


def test_long_replay_uses_next_open_and_adverse_first() -> None:
    campaign = _replay_one(
        _frame(), decision_index=1, atr_stop_multiplier=1.0, max_hold_bars=6
    )
    assert campaign is not None
    assert campaign["entry_price"] == 92
    assert campaign["stop_price"] == 90
    assert campaign["target_price"] == 100
    assert campaign["exit_reason"] == "TARGET"


def test_low_sample_is_evidence_label_not_failure() -> None:
    assert _evidence_grade(79) == "LOW"
    assert _evidence_grade(80) == "MODERATE"
    assert _evidence_grade(200) == "HIGHER"


def test_trial_id_exposes_every_parameter() -> None:
    trial = Trial(2.5, None, 1.5, 12)
    assert trial.trial_id == "long_z2.5_adxnone_atr1.5_h12"


def test_indexed_cost_view_matches_reference() -> None:
    frame = _frame()
    campaign = _replay_one(frame, decision_index=1, atr_stop_multiplier=1.0, max_hold_bars=6)
    assert campaign is not None
    campaign["symbol"] = "TESTUSDT"
    funding = pd.DataFrame([{"timestamp": 4, "funding_rate": 0.0001}])
    reference = build_cost_views(campaign, funding, frame)
    indexed = build_cost_views_indexed(campaign, funding, frame)
    assert indexed["cost_model_v2_base"]["net_bps"] == reference["cost_model_v2_base"]["net_bps"]
    assert indexed["cost_model_v2_stress"]["net_bps"] == reference["cost_model_v2_stress"]["net_bps"]
