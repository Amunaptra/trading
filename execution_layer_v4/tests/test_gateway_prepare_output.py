from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "execution_layer_v4" / "src"))

from gateway_prepare_output import parse_gateway_prepare_output


def test_parse_uses_complete_stdout_when_log_tail_is_invalid_json() -> None:
    payload = {
        "actions": [{"response": {"headers": {"padding": "x" * 5000}}}],
        "after": {
            "symbol": "LINKUSDT",
            "target_leverage": 4,
            "actual_leverage": 4,
            "ready": True,
        },
    }
    stdout = json.dumps(payload, indent=2)

    assert parse_gateway_prepare_output(stdout) == payload
    assert parse_gateway_prepare_output(stdout[-4000:]) is None


def test_parse_rejects_empty_malformed_and_non_object_output() -> None:
    assert parse_gateway_prepare_output("") is None
    assert parse_gateway_prepare_output("{not-json") is None
    assert parse_gateway_prepare_output("[]") is None
