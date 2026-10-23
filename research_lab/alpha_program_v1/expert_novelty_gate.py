from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping


DEFAULT_REGISTRY = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "arch"
    / "alpha_program_v1"
    / "ExpertMechanismRegistryV1.json"
)


@dataclass(frozen=True)
class NoveltyDecision:
    status: str
    reason: str
    matched_mechanism_id: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "status": self.status,
            "reason": self.reason,
            "matched_mechanism_id": self.matched_mechanism_id,
            "execution_authority": "NONE",
        }


def load_registry(path: Path = DEFAULT_REGISTRY) -> Mapping[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != "expert_mechanism_registry_v1":
        raise ValueError("unsupported expert mechanism registry schema")
    mechanisms = payload.get("mechanisms")
    if not isinstance(mechanisms, list) or not mechanisms:
        raise ValueError("mechanism registry must contain at least one entry")
    ids = [item.get("mechanism_id") for item in mechanisms]
    if any(not isinstance(item, str) or not item for item in ids):
        raise ValueError("every mechanism must have a non-empty mechanism_id")
    if len(ids) != len(set(ids)):
        raise ValueError("mechanism_id values must be unique")
    return payload


def evaluate_proposal(
    proposal: Mapping[str, Any], registry: Mapping[str, Any]
) -> NoveltyDecision:
    mechanism_id = str(proposal.get("mechanism_id") or "").strip()
    if not mechanism_id:
        return NoveltyDecision("REJECTED", "MECHANISM_ID_REQUIRED")

    known = {
        str(item["mechanism_id"]): item for item in registry["mechanisms"]
    }
    matched = known.get(mechanism_id)
    if matched is None:
        return NoveltyDecision(
            "OPERATOR_REVIEW_REQUIRED",
            "UNSEEN_MECHANISM_REQUIRES_FALSIFIABILITY_CARD_AND_OPERATOR_DECISION",
        )

    changed = proposal.get("changed_assumptions")
    adr_path = str(proposal.get("operator_adr") or "").strip()
    has_changes = isinstance(changed, list) and any(str(x).strip() for x in changed)
    if not has_changes:
        return NoveltyDecision(
            "REJECTED",
            f"KNOWN_MECHANISM_{matched['verdict']}_NO_MATERIAL_CHANGE",
            mechanism_id,
        )
    if not adr_path:
        return NoveltyDecision(
            "REJECTED",
            "KNOWN_MECHANISM_CHANGE_REQUIRES_OPERATOR_ADR",
            mechanism_id,
        )
    return NoveltyDecision(
        "OPERATOR_REVIEW_REQUIRED",
        "KNOWN_MECHANISM_MATERIAL_CHANGE_DECLARED_REQUIRES_EVIDENCE_REVIEW",
        mechanism_id,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Research-only novelty check for Alpha Program expert proposals."
    )
    parser.add_argument("proposal", type=Path, help="JSON expert proposal")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    args = parser.parse_args()

    registry = load_registry(args.registry)
    proposal = json.loads(args.proposal.read_text(encoding="utf-8"))
    decision = evaluate_proposal(proposal, registry)
    print(json.dumps(decision.to_dict(), indent=2, sort_keys=True))
    return 0 if decision.status == "OPERATOR_REVIEW_REQUIRED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
