from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml


STRATEGY_ID = "coordinated_participation_continuation_v1"
SPEC_SHA256 = "bca92778022a93ee70a514542dcc38d44df1c79755693f911730cb2bee3fe3a2"
CARD_PRESEAL_SHA256 = "e04106c8de63476d3f1ef33bb5c984a9475a509dd77dfa4029c8f399a15c8b05"
CARD_POSTSEAL_SHA256 = "2a8091581723c3813f86ec226bf89c9576b1059688fe0f5711e6ea77f9b1de70"
MARKET_REGIME_SHA256 = "767e61360ff2a7eaca4cb2a5c338ce75f10bd824017dd0f58c845659b7c4c2af"
COST_MODEL_SHA256 = "27c971b8dafff3580082eab0a89c1cf5f4bd84f888c266c58167b36e09d81359"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_operator_seal(root: Path) -> dict[str, Any]:
    root = Path(root)
    base = root / "docs/arch/hypotheses" / STRATEGY_ID
    paths = {
        "spec": base / "HypothesisSpecV1.yaml",
        "card": base / "FalsifiabilityCardV1.yaml",
        "market_regime": root / "docs/arch/contracts/MarketRegimeV1.yaml",
        "cost_model": root / "docs/arch/contracts/CostModelV1.yaml",
    }
    actual = {name: _sha256(path) for name, path in paths.items()}
    expected = {
        "spec": SPEC_SHA256,
        "card": CARD_POSTSEAL_SHA256,
        "market_regime": MARKET_REGIME_SHA256,
        "cost_model": COST_MODEL_SHA256,
    }
    if actual != expected:
        raise RuntimeError(f"coordinated participation contract drift: expected={expected} actual={actual}")

    card = yaml.safe_load(paths["card"].read_text(encoding="utf-8"))
    seal = card.get("operator_seal", {})
    required = {
        "status": "SEALED",
        "verdict": "PASS_VALIDATION_ONLY",
        "spec_sha256": SPEC_SHA256,
        "card_preseal_sha256": CARD_PRESEAL_SHA256,
        "funding_rule_frozen": "rule_A_exclude_FIXED_HORIZON",
        "signature": "OPERATOR_APPROVED_CONTINUE_20260809",
    }
    mismatches = {
        key: {"expected": value, "actual": seal.get(key)}
        for key, value in required.items()
        if seal.get(key) != value
    }
    if card.get("status") != "SEALED_VALIDATION_ONLY":
        mismatches["card.status"] = {
            "expected": "SEALED_VALIDATION_ONLY",
            "actual": card.get("status"),
        }
    if card.get("promotion_eligibility") != "NOT_PROMOTION_ELIGIBLE":
        mismatches["promotion_eligibility"] = {
            "expected": "NOT_PROMOTION_ELIGIBLE",
            "actual": card.get("promotion_eligibility"),
        }
    if mismatches:
        raise RuntimeError(f"coordinated participation seal mismatch: {mismatches}")
    return {
        "status": "PASS",
        "strategy_id": STRATEGY_ID,
        "authority": "VALIDATION_ONLY",
        "promotion_eligibility": "NOT_PROMOTION_ELIGIBLE",
        "funding_rule": required["funding_rule_frozen"],
        "actual_contract_hashes": actual,
        "card_preseal_sha256": CARD_PRESEAL_SHA256,
        "operator_signature": required["signature"],
    }
