from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from research_lab.validation_harness.trend_continuation_pullback_v1 import (
    NOT_PROMOTION_ELIGIBLE,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.dataset_manifest import (
    AS_OF_EXCLUSIVE_MS,
    AUDIT_END_MS,
    AUDIT_START_MS,
    DATA_START_MS,
    TRAIN_END_MS,
    TRAIN_START_MS,
    VALIDATION_END_MS,
    VALIDATION_START_MS,
    build_dataset_manifest as build_reused_dataset_manifest,
    canonical_json_bytes,
    canonical_sha256,
    has_regular_bars,
    is_stablecoin_pair,
    list_symbols,
    load_funding,
    load_klines,
    sha256_file,
    split_for_time,
    utc_iso,
)

from . import HARNESS_VERSION, STRATEGY_ID


EXPECTED_HASHES = {
    "specv1": "ff196a5bf0e5986885d6386fb7293eae74a20d0b43d76df15698467daab1feb9",
    "cardv1_pre_seal": "eaab0a3f77d1eab7dfa9d888f9a7a7e2e6b1966e12ad8ac7d0214d58ff57c637",
    "cardv1_post_seal": "800549d00dc7de5f9d02ca3471ae1ee33d539a73c25168cf5b1c54e9a94b2b9a",
    "seal_record": "35c860837d457a54036f2bf040663b91a77c7e81cc48e7a11d832007df2cebe3",
    "marketregimev1": "767e61360ff2a7eaca4cb2a5c338ce75f10bd824017dd0f58c845659b7c4c2af",
    "costmodelv1": "27c971b8dafff3580082eab0a89c1cf5f4bd84f888c266c58167b36e09d81359",
}

CONTRACT_PATHS = {
    "specv1": "docs/arch/hypotheses/funding_extreme_mean_reversion_v1/HypothesisSpecV1.yaml",
    "cardv1": "docs/arch/hypotheses/funding_extreme_mean_reversion_v1/FalsifiabilityCardV1.yaml",
    "seal_record": "docs/arch/hypotheses/funding_extreme_mean_reversion_v1/SEAL_RECORD.json",
    "marketregimev1": "docs/arch/contracts/MarketRegimeV1.yaml",
    "costmodelv1": "docs/arch/contracts/CostModelV1.yaml",
}


def verify_operator_seal(root: Path) -> dict[str, Any]:
    paths = {key: root / value for key, value in CONTRACT_PATHS.items()}
    actual = {
        "specv1": sha256_file(paths["specv1"]),
        "cardv1_post_seal": sha256_file(paths["cardv1"]),
        "seal_record": sha256_file(paths["seal_record"]),
        "marketregimev1": sha256_file(paths["marketregimev1"]),
        "costmodelv1": sha256_file(paths["costmodelv1"]),
    }
    expected_actual = {
        key: EXPECTED_HASHES[key]
        for key in (
            "specv1",
            "cardv1_post_seal",
            "seal_record",
            "marketregimev1",
            "costmodelv1",
        )
    }
    hash_mismatches = {
        key: {"expected": expected_actual[key], "actual": actual[key]}
        for key in expected_actual
        if actual[key] != expected_actual[key]
    }

    card_text = paths["cardv1"].read_text(encoding="utf-8")
    seal = json.loads(paths["seal_record"].read_text(encoding="utf-8"))
    reused = seal.get("reused_sealed_contracts") or {}
    expected_seal = {
        "spec_sha256": EXPECTED_HASHES["specv1"],
        "card_preseal_sha256": EXPECTED_HASHES["cardv1_pre_seal"],
        "card_postseal_sha256": EXPECTED_HASHES["cardv1_post_seal"],
        "funding_rule_frozen": "rule_A_exclude_FIXED_HORIZON",
        "authority": "VALIDATION_ONLY",
        "verdict": "PASS_CONSERVATIVE_BOUND",
    }
    seal_mismatches = {
        key: {"expected": value, "actual": seal.get(key)}
        for key, value in expected_seal.items()
        if seal.get(key) != value
    }
    reused_expected = {
        "MarketRegimeV1": EXPECTED_HASHES["marketregimev1"],
        "CostModelV1": EXPECTED_HASHES["costmodelv1"],
    }
    reused_mismatches = {
        key: {"expected": value, "actual": reused.get(key)}
        for key, value in reused_expected.items()
        if reused.get(key) != value
    }
    required_tokens = [
        "NOT_PROMOTION_ELIGIBLE",
        "pristine",
        "funding_coverage_constrained",
        "V4/exchange/sermaye",
    ]
    missing_tokens = [token for token in required_tokens if token not in card_text]
    if (
        hash_mismatches
        or seal_mismatches
        or reused_mismatches
        or missing_tokens
        or not seal.get("signature")
    ):
        raise RuntimeError(
            "operator seal verification failed: "
            f"hashes={hash_mismatches}, seal={seal_mismatches}, "
            f"reused={reused_mismatches}, missing={missing_tokens}"
        )
    return {
        "status": "PASS",
        "actual_contract_hashes": actual,
        "sealed": seal,
        "required_tokens": required_tokens,
        "stamp": NOT_PROMOTION_ELIGIBLE,
    }


def build_dataset_manifest(
    root: Path,
    data_root: Path,
    seal: dict[str, Any],
    *,
    workers: int = 8,
) -> dict[str, Any]:
    return build_reused_dataset_manifest(
        root,
        data_root,
        seal,
        workers=workers,
        harness_version=HARNESS_VERSION,
        strategy_id=STRATEGY_ID,
    )
