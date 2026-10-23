from __future__ import annotations

import unittest

from research_lab.alpha_program_v1.cost_model_v2 import (
    CostComponent,
    EvidenceQuality,
    ExecutionLegCost,
    LiquidityRole,
    apply_costs,
)


def component(bps: float, quality: EvidenceQuality = EvidenceQuality.ACTUAL) -> CostComponent:
    return CostComponent(bps=bps, quality=quality, source_ref="fixture://observed")


def taker_leg(*, leg_id: str = "BTCUSDT", funding: float = 0.0) -> ExecutionLegCost:
    return ExecutionLegCost(
        leg_id=leg_id,
        entry_role=LiquidityRole.TAKER,
        exit_role=LiquidityRole.TAKER,
        commission_entry=component(4.0, EvidenceQuality.DECLARED),
        commission_exit=component(4.0, EvidenceQuality.DECLARED),
        spread_entry=component(1.0),
        spread_exit=component(1.0),
        slippage_entry=component(2.0, EvidenceQuality.ESTIMATED),
        slippage_exit=component(3.0, EvidenceQuality.ESTIMATED),
        maker_adverse_entry=component(0.0),
        maker_adverse_exit=component(0.0),
        funding_cashflow_bps=funding,
        funding_source_ref="fixture://funding-events",
    )


class CostModelV2Test(unittest.TestCase):
    def test_signed_funding_is_cashflow_not_flat_penalty(self):
        received = apply_costs(30.0, [taker_leg(funding=2.0)])
        paid = apply_costs(30.0, [taker_leg(funding=-2.0)])
        self.assertEqual(received.friction_bps, 15.0)
        self.assertEqual(received.net_bps, 17.0)
        self.assertEqual(paid.net_bps, 13.0)

    def test_multileg_costs_are_accounted_independently(self):
        result = apply_costs(50.0, [taker_leg(leg_id="PERP"), taker_leg(leg_id="SPOT")])
        self.assertEqual(result.leg_count, 2)
        self.assertEqual(result.friction_bps, 30.0)
        self.assertEqual(result.net_bps, 20.0)
        self.assertEqual(result.evidence_quality, EvidenceQuality.ESTIMATED)

    def test_executable_price_prevents_spread_double_count(self):
        leg = taker_leg()
        with self.assertRaisesRegex(ValueError, "double-counted"):
            ExecutionLegCost(**{**leg.__dict__, "entry_uses_executable_price": True})

    def test_taker_leg_rejects_maker_adverse_selection(self):
        leg = taker_leg()
        with self.assertRaisesRegex(ValueError, "taker entry"):
            ExecutionLegCost(**{**leg.__dict__, "maker_adverse_entry": component(1.0)})

    def test_provenance_is_mandatory(self):
        with self.assertRaisesRegex(ValueError, "source_ref"):
            CostComponent(1.0, EvidenceQuality.ACTUAL, "")


if __name__ == "__main__":
    unittest.main()
