"""CPC contract fixtures only: no historical replay, parameter search or exchange."""
import copy
import random
import unittest

from research_lab.alpha_program_v1.cpc_demo_decision import (
    COOLDOWN_MS, CONTINUITY, RANK_FEATURES, SOURCES, decide,
)

TIME = 100 * COOLDOWN_MS


def fixture():
    rows = []
    for index in range(50):
        row = {f"{name}_rank": 0.0 for name in RANK_FEATURES}
        row.update({name: True for name in CONTINUITY})
        row.update(symbol=f"S{index:03}USDT", decision_time=TIME, quality="VALID",
                   oi_change_6h=0.01, funding_z30=0.0,
                   funding_rate_current=0.00005, funding_quality="DEFINED",
                   funding_quality_version="CPCFundingQualityV1", atr14=1.0,
                   quote_volume=100.0, oi_asof_age_ms=0, funding_asof_age_ms=0,
                   liquidity_coverage_7d=1.0,
                   liquidity_median_daily_quote_30d=20_000_000.0,
                   liquidity_rank_30d=0.5, liquidity_eligible=True,
                   source_refs={name: {"ref": f"fixture:{name}:{index}",
                                       "event_time_ms": TIME, "knowledge_time_ms": TIME,
                                       "quality": "VALID"} for name in SOURCES})
        rows.append(row)
    return {"snapshot_id": "synthetic-contract-v1", "as_of_ms": TIME,
            "universe_count": 50, "feature_counts": {name: 50 for name in RANK_FEATURES},
            "rows": rows}


def eligible(row, strength=0.8):
    for name in RANK_FEATURES:
        row[f"{name}_rank"] = strength
    return row


class CPCDecisionTests(unittest.TestCase):
    def run_decision(self, snapshot, state=None):
        return decide(snapshot, decision_time=TIME, last_selected={} if state is None else state)

    def test_exact_inclusive_boundaries_and_three_means(self):
        snapshot = fixture()
        row = eligible(snapshot["rows"][0])
        row.update(multi_horizon_momentum_rank=0.8, relative_btc_12_rank=0.8,
                   relative_universe_12_rank=0.8, taker_imbalance_rank=0.25,
                   taker_imbalance_change_rank=0.75, quote_volume_log_rank=0.25,
                   quote_volume_z48_rank=0.5, trade_count_z48_rank=0.75,
                   oi_change_6h_z30_rank=0.5, oi_asof_age_ms=1_800_000,
                   funding_asof_age_ms=32_400_000)
        row["source_refs"]["open_interest"]["event_time_ms"] = TIME - 1_800_000
        row["source_refs"]["funding"]["event_time_ms"] = TIME - 32_400_000
        result = self.run_decision(snapshot)
        self.assertEqual(result["status"], "CANDIDATE")
        metrics = result["diagnostics"][0]["metrics"]
        self.assertAlmostEqual(metrics["momentum_rank"], 0.8)
        self.assertEqual(metrics["taker_flow_rank"], 0.5)
        self.assertEqual(metrics["participation_unit_rank"], 0.75)
        self.assertEqual(result["candidate"]["selector_score"], 0.5)

    def test_exclusive_oi_and_funding_boundary(self):
        for field, value, reason in (("oi_change_6h", 0, "oi_nonpositive"),
                                     ("funding_z30", 2, "funding_crowded"),
                                     ("oi_asof_age_ms", 1_800_001, "oi_stale"),
                                     ("funding_asof_age_ms", 32_400_001, "funding_stale")):
            with self.subTest(field=field):
                snapshot = fixture()
                eligible(snapshot["rows"][0])[field] = value
                if field.endswith("_age_ms"):
                    source = "open_interest" if field.startswith("oi_") else "funding"
                    snapshot["rows"][0]["source_refs"][source]["event_time_ms"] = TIME - value
                result = self.run_decision(snapshot)
                self.assertEqual(result["status"], "NO_CANDIDATE")
                self.assertIn(reason, result["diagnostics"][0]["reasons"])

    def test_architectural_liquidity_eligibility_is_mandatory(self):
        snapshot = fixture()
        row = eligible(snapshot["rows"][0])
        row["liquidity_eligible"] = False
        result = self.run_decision(snapshot)
        self.assertEqual(result["status"], "NO_CANDIDATE")
        self.assertIn("liquidity_ineligible", result["diagnostics"][0]["reasons"])

    def test_short_and_opposite_funding(self):
        snapshot = fixture()
        row = eligible(snapshot["rows"][0])
        for name in RANK_FEATURES[:5]:
            row[f"{name}_rank"] = -0.9
        row["funding_z30"] = 3
        self.assertEqual(self.run_decision(snapshot)["candidate"]["side"], "short")
        row["funding_z30"] = -2
        self.assertEqual(self.run_decision(snapshot)["status"], "NO_CANDIDATE")

    def test_no_variation_is_neutral_but_raw_z_remains_null(self):
        snapshot = fixture()
        row = eligible(snapshot["rows"][0])
        row.update(funding_z30=None, funding_quality="NO_VARIATION",
                   funding_rate_current=0.00005)
        result = self.run_decision(snapshot)
        self.assertEqual(result["status"], "CANDIDATE")
        metrics = result["diagnostics"][0]["metrics"]
        self.assertIsNone(metrics["funding_z30_raw"])
        self.assertEqual(metrics["funding_signal_normalized"], 0.0)
        self.assertEqual(metrics["funding_quality"], "NO_VARIATION")

    def test_true_missing_funding_remains_fail_closed(self):
        snapshot = fixture()
        row = eligible(snapshot["rows"][0])
        row.update(funding_z30=None, funding_rate_current=None,
                   funding_quality="INSUFFICIENT_HISTORY")
        result = self.run_decision(snapshot)
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertIn("funding_quality_unavailable:INSUFFICIENT_HISTORY",
                      result["diagnostics"][0]["reasons"])

    def test_absolute_funding_veto_is_directional(self):
        snapshot = fixture()
        row = eligible(snapshot["rows"][0])
        row.update(funding_z30=None, funding_quality="NO_VARIATION",
                   funding_rate_current=0.001)
        result = self.run_decision(snapshot)
        self.assertEqual(result["status"], "NO_CANDIDATE")
        self.assertIn("absolute_funding_crowded", result["diagnostics"][0]["reasons"])
        row["funding_rate_current"] = -0.001
        self.assertEqual(self.run_decision(snapshot)["status"], "CANDIDATE")

    def test_missing_nonfinite_and_bool_features(self):
        for value in (None, float("nan"), float("inf"), -float("inf"), True):
            with self.subTest(value=value):
                snapshot = fixture()
                eligible(snapshot["rows"][0])["funding_z30"] = value
                result = self.run_decision(snapshot)
                self.assertEqual(result["status"], "UNAVAILABLE")
                self.assertIsNone(result["candidate"])

    def test_source_cutoffs_and_quality(self):
        for field, value in (("event_time_ms", TIME + 1), ("knowledge_time_ms", TIME + 1),
                             ("event_time_ms", -1), ("knowledge_time_ms", True),
                             ("quality", "UNKNOWN"), ("ref", "")):
            snapshot = fixture()
            eligible(snapshot["rows"][0])["source_refs"]["open_interest"][field] = value
            self.assertEqual(self.run_decision(snapshot)["status"], "UNAVAILABLE")
        snapshot = fixture()
        row = eligible(snapshot["rows"][0])
        snapshot["as_of_ms"] = TIME + 100
        row["source_refs"]["open_interest"]["knowledge_time_ms"] = TIME + 100
        self.assertEqual(self.run_decision(snapshot)["status"], "CANDIDATE")

    def test_global_bad_timestamps_counts_and_duplicates(self):
        for field, value in (("as_of_ms", True), ("as_of_ms", -1),
                             ("as_of_ms", float("inf")), ("universe_count", 49),
                             ("universe_count", True), ("snapshot_id", "")):
            snapshot = fixture()
            snapshot[field] = value
            self.assertEqual(self.run_decision(snapshot)["status"], "UNAVAILABLE")
        snapshot = fixture()
        snapshot["rows"][1]["symbol"] = snapshot["rows"][0]["symbol"]
        self.assertIn("duplicate_symbols", self.run_decision(snapshot)["reasons"])
        snapshot = fixture()
        snapshot["feature_counts"][RANK_FEATURES[0]] = 49
        self.assertEqual(self.run_decision(snapshot)["status"], "UNAVAILABLE")

    def test_top1_then_cooldown_no_runner_up_and_exact_24h(self):
        snapshot = fixture()
        first = eligible(snapshot["rows"][0], 0.9)["symbol"]
        eligible(snapshot["rows"][1], 0.8)
        self.assertEqual(self.run_decision(snapshot, {first: TIME - COOLDOWN_MS + 1})["status"],
                         "NO_CANDIDATE")
        result = self.run_decision(snapshot, {first: TIME - COOLDOWN_MS})
        self.assertEqual(result["candidate"]["symbol"], first)
        for invalid in (True, -1, TIME + 1, float("nan")):
            self.assertEqual(self.run_decision(snapshot, {first: invalid})["status"], "UNAVAILABLE")

    def test_permutation_id_and_no_mutation(self):
        snapshot = fixture()
        eligible(snapshot["rows"][0])
        eligible(snapshot["rows"][1])
        state = {"OTHERUSDT": 0}
        before, state_before = copy.deepcopy(snapshot), dict(state)
        expected = self.run_decision(snapshot, state)
        self.assertEqual(snapshot, before)
        self.assertEqual(state, state_before)
        random.Random(7).shuffle(snapshot["rows"])
        self.assertEqual(self.run_decision(snapshot, state), expected)
        snapshot["snapshot_id"] = "different"
        self.assertNotEqual(self.run_decision(snapshot)["candidate"]["candidate_id"],
                            expected["candidate"]["candidate_id"])

    def test_capacity_precedes_complete_row_eligibility(self):
        snapshot = fixture()
        eligible(snapshot["rows"][0])
        # Missing funding does not invalidate membership or precomputed ranks.
        del snapshot["rows"][1]["funding_z30"]
        self.assertEqual(self.run_decision(snapshot)["status"], "CANDIDATE")

    def test_age_and_bar_evidence_consistency(self):
        for source in SOURCES:
            snapshot = fixture()
            eligible(snapshot["rows"][0])["source_refs"][source]["event_time_ms"] -= 1
            self.assertEqual(self.run_decision(snapshot)["status"], "UNAVAILABLE")

    def test_nonpositive_atr_after_top1_has_no_fallback(self):
        snapshot = fixture()
        eligible(snapshot["rows"][0], 0.9)["atr14"] = 0
        eligible(snapshot["rows"][1], 0.8)
        result = self.run_decision(snapshot)
        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertEqual(result["reasons"], ["top1_risk_undefined"])


if __name__ == "__main__":
    unittest.main()
