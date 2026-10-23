import unittest

from research_lab.cpc_successor_v1.orchestrator import build_bounded_shortlist, rejection_reasons


THRESHOLDS = {
    "min_regime_confidence": 0.6,
    "max_entry_extension_r": 1.0,
    "min_remaining_target_space_r": 2.25,
    "min_quote_volume_24h": 10_000_000,
}


def row(symbol="AAAUSDT", side="long", direction="UP", confidence=.8,
        extension=.4, room=3.0, volume=20_000_000, status="EVIDENCE_READY"):
    return {
        "symbol": symbol, "side": side, "status": status,
        "runtime_authority": "NONE", "execution_authority": "NONE",
        "regime": {"direction": direction, "confidence": confidence},
        "movement": {"pre_entry_extension_r": extension, "remaining_target_space_r": room},
        "liquidity_context": {"quote_volume_24h": volume},
    }


class OrchestratorTests(unittest.TestCase):
    def test_deterministic_lexicographic_shortlist_without_score(self):
        rows = [row("CCCUSDT", confidence=.7), row("BBBUSDT", confidence=.9), row("AAAUSDT", confidence=.9)]
        result = build_bounded_shortlist(rows, thresholds=THRESHOLDS, max_shortlist=2)
        self.assertEqual([x["symbol"] for x in result["shortlist"]], ["AAAUSDT", "BBBUSDT"])
        self.assertTrue(result["shortlist_truncated"])
        self.assertNotIn("score", result["shortlist"][0])
        self.assertFalse(result["eligible_for_execution"])

    def test_long_short_alignment_and_measurement_bounds(self):
        rows = [
            row("LONGOKUSDT"), row("LONGBADUSDT", direction="DOWN"),
            row("SHORTOKUSDT", side="short", direction="DOWN"),
            row("SHORTBADUSDT", side="short", direction="UP"),
            row("LATEUSDT", extension=1.01), row("NOROOMUSDT", room=2.24),
            row("THINUSDT", volume=9_999_999),
        ]
        result = build_bounded_shortlist(rows, thresholds=THRESHOLDS, max_shortlist=12)
        self.assertEqual({x["symbol"] for x in result["shortlist"]}, {"LONGOKUSDT", "SHORTOKUSDT"})
        self.assertEqual(result["rejection_counts"]["regime_direction_not_aligned"], 2)
        self.assertEqual(result["rejection_counts"]["movement_overextended"], 1)
        self.assertEqual(result["rejection_counts"]["insufficient_structural_room"], 1)
        self.assertEqual(result["rejection_counts"]["causal_quote_volume_below_bound"], 1)

    def test_partial_and_authorized_rows_fail_closed(self):
        partial = row(status="EVIDENCE_PARTIAL")
        authorized = row("BADUSDT")
        authorized["execution_authority"] = "V4"
        result = build_bounded_shortlist([partial, authorized], thresholds=THRESHOLDS, max_shortlist=3)
        self.assertEqual(result["shortlist"], [])
        self.assertEqual(result["rejection_counts"], {"authority_not_none": 1, "structure_not_ready": 1})

    def test_invalid_cap_rejected(self):
        with self.assertRaisesRegex(ValueError, "invalid_max_shortlist"):
            build_bounded_shortlist([], thresholds=THRESHOLDS, max_shortlist=0)

    def test_nonfinite_measurement_is_not_eligible(self):
        result = build_bounded_shortlist([row(confidence=float('nan'))], thresholds=THRESHOLDS, max_shortlist=12)
        self.assertEqual(result['shortlist_count'], 0)
        self.assertEqual(result['rejection_counts'], {'required_measurement_invalid': 1})

    def test_zero_eligible_still_measures_rejected_controls_without_promotion(self):
        rows = [row('EARLYUSDT', confidence=.39, extension=2.04, room=.28),
                row('LATEUSDT', confidence=.788, extension=3.58, room=.495)]
        result = build_bounded_shortlist(rows, thresholds=THRESHOLDS, max_shortlist=12)
        self.assertEqual(result['shortlist_count'], 0)
        self.assertEqual(len(result['measurement_watchlist']), 2)
        self.assertEqual(result['selection_diagnostics']['all_gate_failure_counts']['movement_overextended'], 2)
        self.assertEqual(result['selection_diagnostics']['by_side']['long']['confidence_pass_and_geometry_fail'], 1)
        self.assertTrue(all(r['measurement_cohort'] == 'REJECTED_CONTROL' for r in result['measurement_watchlist']))
        self.assertFalse(result['eligible_for_execution'])

    def test_invalid_missing_opposite_and_thin_are_never_controls(self):
        result = build_bounded_shortlist([
            row(status='EVIDENCE_PARTIAL'), row('OPPOSITEUSDT', direction='DOWN'),
            row('THINUSDT', confidence=.3, volume=1), row('BADUSDT', confidence=float('nan')),
            None,
        ], thresholds=THRESHOLDS, max_shortlist=12)
        self.assertEqual(result['measurement_watchlist'], [])

    def test_controls_share_cap_and_strict_rows_have_priority(self):
        rows = [row(f'C{i}USDT', confidence=.3) for i in range(50)] + [row('STRICTUSDT')]
        result = build_bounded_shortlist(rows, thresholds=THRESHOLDS, max_shortlist=3)
        shuffled = build_bounded_shortlist(list(reversed(rows)), thresholds=THRESHOLDS, max_shortlist=3)
        self.assertEqual(result['measurement_watchlist'], shuffled['measurement_watchlist'])
        self.assertEqual(len(result['measurement_watchlist']), 3)
        self.assertEqual(result['measurement_watchlist'][0]['symbol'], 'STRICTUSDT')
        self.assertEqual(result['measurement_watchlist'][0]['measurement_cohort'], 'STRICT_ELIGIBLE')

    def test_all_reasons_keep_first_failure_contract(self):
        self.assertEqual(rejection_reasons(row(confidence=.3, extension=4, room=.1), THRESHOLDS),
            ['regime_confidence_below_bound', 'movement_overextended', 'insufficient_structural_room'])


if __name__ == "__main__":
    unittest.main()
