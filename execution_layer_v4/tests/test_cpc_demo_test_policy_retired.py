"""Pins CPC V7's full new-entry retirement.

The operator retired "CPC V7 new-entry authority" on 2026-10-01
(approval_ref operator_retired_cpc_v7_entry_authority_20261001) without
qualification. That decision flipped automatic_execution_enabled=false in
research_lab/config/cpc_portfolio_demo_policy_v2.json (the V2/portfolio
runtime, cpc_portfolio_runtime_once.py). It did not touch
cpc_demo_test_policy.json, which is the default policy for the older,
separate single-candidate runtime (cpc_runtime_once.py). That runtime is not
currently wired into any systemd timer or shell chain in this repo, but
leaving its policy armed is inconsistent with an unqualified retirement
decision and is a live risk if anyone ever re-wires or manually runs it.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = ROOT / "research_lab" / "config" / "cpc_demo_test_policy.json"


class CpcDemoTestPolicyRetiredTest(unittest.TestCase):
    def test_automatic_execution_is_disabled_consistent_with_v7_retirement(self):
        policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
        self.assertFalse(
            bool(policy.get("automatic_execution_enabled")),
            "cpc_demo_test_policy.json still authorizes automatic execution "
            "for the V1 single-candidate path even though CPC V7 new-entry "
            "authority was retired operator-wide on 2026-10-01.",
        )


if __name__ == "__main__":
    unittest.main()
