from research_lab.alpha_program_v1.spec_liquidation_shock_q95_24h_holdout_v1 import build_spec


def test_spec_is_stable_and_holdout_only() -> None:
    first = build_spec()
    assert first == build_spec()
    assert first["trigger_percentile"] == "0.95"
    assert first["universe"] == ["BTC", "ETH"]
    assert first["holdout_read"] == "ONE_SHOT_ONLY"
    assert first["runtime_authority"] == "NONE"
    assert len(first["spec_payload_sha256"]) == 64
