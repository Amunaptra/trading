import pandas as pd

from research_lab.alpha_program_v1.evaluate_liquidation_shock_development_surface_v1 import (
    _summary,
    evaluate_event,
)
from research_lab.alpha_program_v1.spec_liquidation_shock_development_surface_v1 import build_spec


def test_spec_is_stable() -> None:
    assert build_spec() == build_spec()
    assert len(build_spec()["spec_payload_sha256"]) == 64


def test_entry_waits_for_trigger_bin_close() -> None:
    event = {"event_id": "e1", "asset": "BTC", "trigger_percentile": "0.95", "trigger_bin_starts_ms": [0]}
    bars = pd.DataFrame([
        {"open_time": 900000, "close_time": 1199999, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5},
        {"open_time": 1800000, "close_time": 2099999, "open": 102.0, "high": 103.0, "low": 101.0, "close": 102.5},
    ])
    funding = pd.DataFrame(columns=["timestamp", "funding_rate"])
    rows = evaluate_event(event, bars, funding, [15])
    assert rows[0]["entry_time_ms"] == 900000
    assert rows[0]["entry_price"] == 100.0
    assert rows[0]["gross_bps"] == 200.0


def test_summary_reports_losses_without_binary_mechanism_label() -> None:
    summary = _summary([{"gross_bps": -1, "base_net_bps": -19, "stress_net_bps": -27, "mfe_bps": 2, "mae_bps": -3}])
    assert summary["events"] == 1
    assert summary["mean_base_net_bps"] == -19
