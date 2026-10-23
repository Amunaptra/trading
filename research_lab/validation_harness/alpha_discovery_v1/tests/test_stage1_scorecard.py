from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from research_lab.validation_harness.alpha_discovery_v1.family_scorers import (
    score_families,
)
from research_lab.validation_harness.alpha_discovery_v1.feature_panel import (
    RANK_FEATURES,
    _regular_bars,
    _winsorized_rank,
    build_cross_section_panel,
    build_symbol_features,
)
from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
    ExplicitBounds,
    build_manifest,
    sha256_file,
)
from research_lab.validation_harness.alpha_discovery_v1.label_panel import (
    build_forward_label_panel,
    generate_raw_replays,
)
from research_lab.validation_harness.alpha_discovery_v1.scorecard import (
    evaluate_hypothesis,
)
from research_lab.validation_harness.alpha_discovery_v1.scoring_contract import (
    load_scoring_contract,
)
from research_lab.validation_harness.alpha_discovery_v1.regime_panel import (
    apply_regime_labels as apply_local_regime_labels,
    compute_regime_features as compute_local_regime_features,
    fit_train_thresholds as fit_local_regime_thresholds,
)
from research_lab.validation_harness.alpha_discovery_v1.walk_forward import (
    cross_section_top1,
    fit_no_trade_threshold,
    ic_diagnostics,
    newey_west_mean_test,
    select_validation_top1,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.regime_labeler import (
    apply_regime_labels as apply_reference_regime_labels,
    compute_regime_features as compute_reference_regime_features,
    fit_train_thresholds as fit_reference_regime_thresholds,
)

from research_lab.validation_harness.alpha_discovery_v1.tests.test_stage0_golden_and_leakage import (
    HOUR,
    bars,
)


FAMILIES = {
    "volume_confirmed_participation": {
        "formula": "price_direction_times_positive_confirmation",
        "price_anchor": "return_4_rank",
        "confirmation_terms": [
            {"column": "quote_volume_log_rank", "coefficient": 1.0},
            {"column": "quote_volume_z48_rank", "coefficient": 1.0},
            {"column": "trade_count_z48_rank", "coefficient": 1.0},
        ],
    },
    "positioning_confirmation": {
        "formula": "price_direction_times_positive_oi_confirmation",
        "price_anchor": "return_4_rank",
        "oi_rank": "oi_change_6h_z30_rank",
        "oi_raw": "oi_change_6h",
        "funding_veto": {
            "column": "funding_z30",
            "absolute_threshold": 2.0,
        },
    },
}


def scorer_panel(count: int = 50) -> pd.DataFrame:
    index = np.arange(count, dtype="float64")
    return pd.DataFrame(
        {
            "decision_time": 1000,
            "symbol": [f"S{i:03d}USDT" for i in range(count)],
            "btc_exact_bar": True,
            "btc_regular_13": True,
            "btc_regular_62": True,
            "regular_5": True,
            "regular_25": True,
            "regular_26": True,
            "regular_49": True,
            "regular_62": True,
            "quote_volume": 1000.0,
            "return_4_rank": np.linspace(-1.0, 1.0, count),
            "quote_volume_log_rank": np.linspace(-1.0, 1.0, count),
            "quote_volume_z48_rank": np.linspace(-1.0, 1.0, count),
            "trade_count_z48_rank": np.linspace(-1.0, 1.0, count),
            "oi_change_6h_z30_rank": np.linspace(-1.0, 1.0, count),
            "oi_change_6h": 0.01,
            "oi_regular_6h": True,
            "oi_asof_age_ms": 60_000,
            "funding_asof_age_ms": HOUR,
            "funding_z30": 0.0,
        }
    )


class Stage1ScorecardTests(unittest.TestCase):
    def test_scoring_contract_hash_and_json(self) -> None:
        root = Path(__file__).resolve().parents[4]
        contract = load_scoring_contract(root)
        self.assertEqual(contract["status"], "FROZEN_BEFORE_SCORECARD")
        self.assertEqual(len(contract["families"]), 6)
        v1_path = root / "docs/arch/alpha_discovery_v1/Stage1ScoringContractV1.yaml"
        self.assertEqual(
            sha256_file(v1_path),
            "d86d30e78e4867f493fafcf4c50dbd4287681e596ebcc51e5390d4039fc95dd3",
        )
        self.assertEqual(
            contract["supersedes_contract"]["sha256"],
            sha256_file(v1_path),
        )
        self.assertNotEqual(
            contract["round4_remeasurement"]["required_output_dir"],
            contract["round4_remeasurement"]["forbidden_output_dir"],
        )

    def test_confirmation_families_do_not_invert_price_direction(self) -> None:
        frame = scorer_panel()
        scored = score_families(frame, FAMILIES)
        volume = scored["score__volume_confirmed_participation"].dropna()
        volume = volume[volume.ne(0.0)]
        positioning = scored["score__positioning_confirmation"].dropna()
        positioning = positioning[positioning.ne(0.0)]
        self.assertTrue(
            (
                np.sign(volume)
                == np.sign(scored.loc[volume.index, "return_4_rank"])
            ).all()
        )
        self.assertTrue(
            (
                np.sign(positioning)
                == np.sign(scored.loc[positioning.index, "return_4_rank"])
            ).all()
        )

    def test_family_requires_fifty_eligible_symbols(self) -> None:
        scored = score_families(scorer_panel(49), FAMILIES)
        self.assertTrue(
            scored["score__volume_confirmed_participation"].isna().all()
        )

    def test_positioning_requires_positive_raw_oi_and_respects_veto(self) -> None:
        frame = scorer_panel()
        frame.loc[0, "oi_change_6h"] = -0.01
        frame.loc[1, ["return_4_rank", "funding_z30"]] = [0.5, 2.5]
        scored = score_families(frame, FAMILIES)
        self.assertTrue(pd.isna(scored.loc[0, "score__positioning_confirmation"]))
        self.assertTrue(pd.isna(scored.loc[1, "score__positioning_confirmation"]))

    def test_positioning_requires_defined_funding_zscore(self) -> None:
        frame = scorer_panel(51)
        frame.loc[0, "funding_z30"] = np.nan
        scored = score_families(frame, FAMILIES)
        self.assertTrue(pd.isna(scored.loc[0, "score__positioning_confirmation"]))
        self.assertEqual(
            int(scored["score__positioning_confirmation"].notna().sum()),
            50,
        )

    def test_regularity_window_includes_full_shift_lookback(self) -> None:
        open_time = pd.Series(np.arange(30, dtype="int64") * HOUR)
        open_time.loc[6:] += HOUR
        regular_25 = _regular_bars(open_time, HOUR, 25)
        self.assertFalse(bool(regular_25.iloc[-1]))

    def test_top1_tie_is_symbol_ascending_and_zero_is_no_trade(self) -> None:
        frame = pd.DataFrame(
            {
                "decision_time": [1000, 1000, 2000],
                "symbol": ["BUSDT", "AUSDT", "CUSDT"],
                "score": [-0.8, 0.8, 0.0],
            }
        )
        top = cross_section_top1(frame, "score")
        self.assertEqual(top.iloc[0]["symbol"], "AUSDT")
        _, selected = select_validation_top1(frame, "score", 0.0)
        self.assertEqual(selected["symbol"].tolist(), ["AUSDT"])

    def test_winsorized_rank_is_centered_and_mirror_invariant(self) -> None:
        values = pd.Series(np.arange(50, dtype="float64"))
        ranked = _winsorized_rank(values)
        mirrored = _winsorized_rank(-values)
        self.assertAlmostEqual(float(ranked.mean()), 0.0, places=15)
        self.assertAlmostEqual(float(ranked.min()), -float(ranked.max()), places=15)
        np.testing.assert_allclose(
            mirrored.to_numpy(),
            -ranked.to_numpy(),
            rtol=0.0,
            atol=1e-15,
        )

    def test_winsorized_rank_preserves_nan_and_tied_mirror(self) -> None:
        values = pd.Series(
            [np.nan, *([1.0] * 12), *([2.0] * 13), *([3.0] * 25), np.nan],
            dtype="float64",
        )
        ranked = _winsorized_rank(values)
        mirrored = _winsorized_rank(-values)
        self.assertTrue(ranked.isna().equals(values.isna()))
        self.assertTrue(mirrored.isna().equals(values.isna()))
        np.testing.assert_allclose(
            mirrored.dropna().to_numpy(),
            -ranked.dropna().to_numpy(),
            rtol=0.0,
            atol=1e-15,
        )
        self.assertAlmostEqual(float(ranked.dropna().mean()), 0.0, places=15)

    def test_all_equal_cross_section_is_no_trade(self) -> None:
        ranked = _winsorized_rank(pd.Series(np.ones(50, dtype="float64")))
        np.testing.assert_array_equal(ranked.to_numpy(), np.zeros(50))
        frame = pd.DataFrame(
            {
                "decision_time": np.full(50, 1000, dtype="int64"),
                "symbol": [f"S{index:02d}" for index in range(50)],
                "score": ranked,
            }
        )
        _, selected = select_validation_top1(frame, "score", 0.0)
        self.assertTrue(selected.empty)

    def test_top1_selection_is_score_mirror_invariant(self) -> None:
        values = pd.Series(np.arange(50, dtype="float64"))
        ranked = _winsorized_rank(values)
        frame = pd.DataFrame(
            {
                "decision_time": np.full(50, 1000, dtype="int64"),
                "symbol": [f"S{index:02d}" for index in range(50)],
                "score": ranked,
            }
        )
        _, selected = select_validation_top1(frame, "score", 0.0)
        mirrored_frame = frame.copy()
        mirrored_frame["score"] = -mirrored_frame["score"]
        _, mirrored = select_validation_top1(mirrored_frame, "score", 0.0)
        self.assertEqual(selected.iloc[0]["symbol"], mirrored.iloc[0]["symbol"])
        self.assertNotEqual(selected.iloc[0]["side"], mirrored.iloc[0]["side"])

    def test_multitime_top1_tie_is_mirror_invariant(self) -> None:
        frame = pd.DataFrame(
            {
                "decision_time": [1000, 1000, 2000, 2000],
                "symbol": ["B", "A", "D", "C"],
                "score": [-0.8, 0.8, -0.9, 0.9],
            }
        )
        _, selected = select_validation_top1(frame, "score", 0.0)
        mirrored_frame = frame.copy()
        mirrored_frame["score"] = -mirrored_frame["score"]
        _, mirrored = select_validation_top1(mirrored_frame, "score", 0.0)
        self.assertEqual(selected["symbol"].tolist(), mirrored["symbol"].tolist())
        self.assertEqual(selected["side"].tolist(), ["long", "long"])
        self.assertEqual(mirrored["side"].tolist(), ["short", "short"])

    def test_train_threshold_is_unchanged_by_validation_mutation(self) -> None:
        train = pd.DataFrame(
            {
                "decision_time": [1000, 1000, 2000, 2000],
                "symbol": ["A", "B", "A", "B"],
                "score": [0.2, -0.1, 0.4, -0.3],
            }
        )
        first = fit_no_trade_threshold(train, "score", 0.5)
        self.assertAlmostEqual(first["threshold"], 0.25)
        validation = train.copy()
        validation["score"] *= 1000.0
        second = fit_no_trade_threshold(train, "score", 0.5)
        self.assertEqual(first, second)

    def test_regime_adapter_has_golden_parity_without_runtime_import(self) -> None:
        start = 1_770_768_000_000
        frame = bars(700, 4 * HOUR, start_ms=start)
        local_features = compute_local_regime_features(frame)
        reference_features = compute_reference_regime_features(frame)
        pd.testing.assert_frame_equal(local_features, reference_features)
        local_thresholds = fit_local_regime_thresholds(
            local_features,
            "golden-code",
        )
        reference_thresholds = fit_reference_regime_thresholds(
            reference_features,
            "golden-code",
            "offline-stage1-uncommitted",
        )
        self.assertEqual(local_thresholds, reference_thresholds)
        pd.testing.assert_frame_equal(
            apply_local_regime_labels(local_features, local_thresholds),
            apply_reference_regime_labels(
                reference_features,
                reference_thresholds,
            ),
        )
        root = Path(__file__).resolve().parents[4]
        runner = (
            root
            / "research_lab/validation_harness/alpha_discovery_v1/run_discovery.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn(
            "trend_continuation_pullback_v1.regime_labeler",
            runner,
        )

    def test_hac_does_not_cross_fold_boundaries(self) -> None:
        frame = pd.DataFrame(
            {
                "decision_time": np.arange(8, dtype="int64") * HOUR,
                "rank_ic": [1.0, 1.0, 1.0, -1.0, 1.0, -1.0, -1.0, -1.0],
                "fold": ["A"] * 4 + ["B"] * 4,
            }
        )
        blocked = ic_diagnostics(frame, 3)
        unblocked = ic_diagnostics(frame.drop(columns="fold"), 3)
        self.assertEqual(blocked["fold_boundary_covariance"], "excluded")
        self.assertNotEqual(
            blocked["standard_error"],
            unblocked["standard_error"],
        )

    def test_manifest_is_invariant_to_file_order_and_duplicates(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = root / "a.bin"
            second = root / "b.bin"
            first.write_bytes(b"a")
            second.write_bytes(b"b")
            bounds = ExplicitBounds(0, 1000)
            ordered = build_manifest(
                root,
                root,
                bounds,
                [first, second],
            )
            shuffled = build_manifest(
                root,
                root,
                bounds,
                [second, first, second],
            )
            self.assertEqual(
                ordered["manifest_payload_sha256"],
                shuffled["manifest_payload_sha256"],
            )

    def test_removing_symbol_changes_only_current_or_later_cross_sections(self) -> None:
        frames = {}
        for index in range(51):
            rows = []
            for decision_time in (1000, 2000):
                value = float(index + decision_time / 1000)
                rows.append(
                    {
                        "symbol": f"S{index:03d}USDT",
                        "decision_time": decision_time,
                        "membership_eligible": True,
                        "log_return_1": value / 1000,
                        "distance_ema50": value / 100,
                        "quote_volume": 1000.0 + value,
                        "new_high_24": False,
                        "new_low_24": False,
                        **{feature: value for feature in RANK_FEATURES},
                    }
                )
            frames[str(index)] = pd.DataFrame(rows)
        original, _, _ = build_cross_section_panel(frames)
        changed = {key: value.copy() for key, value in frames.items()}
        changed["50"] = changed["50"][
            changed["50"]["decision_time"] < 2000
        ]
        after, _, _ = build_cross_section_panel(changed)
        pd.testing.assert_frame_equal(
            original[original["decision_time"] == 1000].reset_index(drop=True),
            after[after["decision_time"] == 1000].reset_index(drop=True),
        )

    def test_snapshot_breadth_and_chronos_cannot_enter_feature_schema(self) -> None:
        frame = bars(100, HOUR)
        features = build_symbol_features(
            "TESTUSDT",
            "1h",
            frame,
            frame,
            pd.DataFrame(),
            pd.DataFrame(),
            0,
        )
        forbidden = {
            column
            for column in features.columns
            if "chronos" in column.lower()
            or "snapshot" in column.lower()
        }
        self.assertFalse(forbidden)

    def test_vector_label_matches_raw_replay_horizon(self) -> None:
        frame = bars(40, HOUR)
        labels, exclusions = build_forward_label_panel(
            "TESTUSDT",
            "1h",
            frame,
            0,
        )
        replays, replay_exclusions = generate_raw_replays(
            "TESTUSDT",
            "1h",
            frame,
            0,
        )
        self.assertFalse(exclusions)
        self.assertFalse(replay_exclusions)
        first_label = labels.iloc[0]
        first_replay = replays[0]
        self.assertEqual(
            int(first_label["decision_time"]),
            first_replay["decision_time"],
        )
        self.assertEqual(
            int(first_label["entry_time"]),
            first_replay["entry_time"],
        )
        self.assertEqual(
            int(first_label["exit_time"]),
            first_replay["exit_time"],
        )

    def test_newey_west_is_deterministic(self) -> None:
        values = [0.01, 0.02, -0.01, 0.03, 0.02, 0.01]
        first = newey_west_mean_test(values, 3)
        second = newey_west_mean_test(values, 3)
        self.assertEqual(first, second)
        self.assertEqual(first["max_lag"], 3)

    def test_empty_economics_cannot_pass_scorecard(self) -> None:
        report = evaluate_hypothesis(
            family="test",
            timeframe="1h",
            ic={
                "mean": 0.04,
                "t_stat": 4.0,
                "positive_utc_week_fraction": 1.0,
            },
            q_value=0.01,
            fold_ic_means={"A": 0.04, "B": 0.04, "C": 0.04},
            top1_records=[],
            raw_density={"candidates_per_utc_day": 10.0},
            funding_coverage={"funding_coverage_constrained": False},
        )
        self.assertEqual(report["verdict"], "HARD_STOP_PLATFORM_FLOOR")
        self.assertNotIn("raw_candidate_density", report["gate_B"]["checks"])


if __name__ == "__main__":
    unittest.main()
