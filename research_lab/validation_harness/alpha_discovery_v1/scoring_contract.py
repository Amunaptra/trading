from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .dataset_panel import sha256_file


STAGE1_SCORING_CONTRACT_V1_SHA256 = (
    "d86d30e78e4867f493fafcf4c50dbd4287681e596ebcc51e5390d4039fc95dd3"
)
STAGE1_SCORING_CONTRACT_SHA256 = (
    "5b65ccf25a5acad4fb2157b4f6f5d7767ec941834692a1214befc21dede1bbad"
)


def load_scoring_contract(root: Path) -> dict[str, Any]:
    path = root / "docs/arch/alpha_discovery_v1/Stage1ScoringContractV2.yaml"
    v1_path = root / "docs/arch/alpha_discovery_v1/Stage1ScoringContractV1.yaml"
    v1_actual = sha256_file(v1_path)
    if v1_actual != STAGE1_SCORING_CONTRACT_V1_SHA256:
        raise RuntimeError(
            "Stage1ScoringContractV1 preservation failure: "
            f"expected={STAGE1_SCORING_CONTRACT_V1_SHA256} actual={v1_actual}"
        )
    actual = sha256_file(path)
    if actual != STAGE1_SCORING_CONTRACT_SHA256:
        raise RuntimeError(
            "Stage1ScoringContractV2 hash drift: "
            f"expected={STAGE1_SCORING_CONTRACT_SHA256} actual={actual}"
        )
    contract = json.loads(path.read_text(encoding="utf-8"))
    if contract["schema_version"] != "Stage1ScoringContractV2":
        raise RuntimeError("Stage1 scoring contract schema drift")
    if (
        contract["supersedes_contract"]["sha256"]
        != STAGE1_SCORING_CONTRACT_V1_SHA256
    ):
        raise RuntimeError("Stage1 V1 supersedes hash drift")
    if contract["status"] != "FROZEN_BEFORE_SCORECARD":
        raise RuntimeError("Stage1 scoring contract is not frozen")
    if contract["promotion_eligibility"] != "NOT_PROMOTION_ELIGIBLE":
        raise RuntimeError("Stage1 scoring contract eligibility drift")
    contract["contract_file_sha256"] = actual
    return contract
