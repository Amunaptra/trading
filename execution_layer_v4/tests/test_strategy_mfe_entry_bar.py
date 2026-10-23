from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
V4 = ROOT / "execution_layer_v4"
sys.path.insert(0, str(V4))

from profit_lock_mirror_once import fully_observed_position_bars


def test_partial_entry_hour_is_excluded_from_bar_mfe() -> None:
    bars = [
        {"open_time": 1_000, "close_time": 4_599, "high": 120, "low": 80},
        {"open_time": 4_600, "close_time": 8_199, "high": 110, "low": 90},
    ]
    assert fully_observed_position_bars(bars, 2_000) == [bars[1]]


def test_no_first_seen_time_fails_closed() -> None:
    assert fully_observed_position_bars(
        [{"open_time": 1_000, "close_time": 4_599}],
        0,
    ) == []


def main() -> None:
    test_partial_entry_hour_is_excluded_from_bar_mfe()
    test_no_first_seen_time_fails_closed()
    print("manual_strategy_mfe_entry_bar_tests=2_pass")


if __name__ == "__main__":
    main()
