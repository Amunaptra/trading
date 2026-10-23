from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.client
import importlib.metadata
import json
import math
import os
import platform
import shutil
import socket
import struct
import urllib.request
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import yaml


STAMP = "NOT_PROMOTION_ELIGIBLE"
AUTHORITY = "VALIDATION_ONLY"
CONTRACT_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCorrectionContractV2_3.yaml"
)
CARD_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCorrectionCardV2_3.yaml"
)
PLAN_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCorrectionPlanV2_3.md"
)
OPERATOR_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCorrectionSealV2_3.json"
)
IMPLEMENTATION_SEAL_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCorrectionImplementationSealV2_3.json"
)
FINALITY_LEDGER_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "finality_audit_v2_2/finality_ledger.parquet"
)
FINALITY_EXPOSURE_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "finality_audit_v2_2/included_attempt_exposure.parquet"
)
BASE_SNAPSHOT_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/input_snapshot"
)
BASE_MANIFEST_REL = Path(
    "docs/arch/magnitude_feasibility_v1/InputSnapshotManifestV1.json"
)
OLD_RUN_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/outputs/run1"
)
CORRECTED_RUN_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/"
    "outputs/run1_corrected_v2_3"
)
PACKAGE_REL = Path(
    "research_lab/validation_harness/magnitude_feasibility_v1/correction_v2_3"
)

EXPECTED_CONTRACT_SHA256 = (
    "f136e0120ff132a35298a0de3b79ec559970dc8c5765b261c9dde13eaed35c2d"
)
EXPECTED_CARD_SHA256 = (
    "5fb50b9d677b24d23832018c51efd93037f2724d83cf1d7734508e5ddf8c3456"
)
EXPECTED_PLAN_SHA256 = (
    "78e052fc3270cddb1556f32a24453f6c7c29dc040f6dbc8694dc524d6f311070"
)
EXPECTED_OPERATOR_SEAL_SHA256 = (
    "8eb562db87c8ce7ff7fc015c5fca54710a0797cdaa2f58b9631115b650c549f7"
)
EXPECTED_FINALITY_LEDGER_SHA256 = (
    "61fc16e820981a67f13415e00cc33541817811e32e52cbc076f4473580d989e4"
)
EXPECTED_EXPOSURE_SHA256 = (
    "655ce5c67fcc9a08251108c543e12112b5058575a27d93cc82cac1cb472c4beb"
)
EXPECTED_BASE_MANIFEST_SHA256 = (
    "956b0bf9e211957556d08d8485205a494863bf3f773f6e4ff507c14777f922e3"
)
EXPECTED_OLD_ATTEMPT_SHA256 = (
    "30741dcde5330e4047a1b886c01031699bbbb841834221fe9d1607862babda0f"
)
EXPECTED_OLD_PAIRED_SHA256 = (
    "1c89cb14645bf15594bb7fc35e44731b151c1594acda71dbb919420017db0b10"
)
EXPECTED_OLD_REPORT_SHA256 = (
    "2fa9bfc72d0120307844311365eb3a5eaa1809c82d6c95eef4ab002f41903299"
)
EXPECTED_ATTEMPT_DIGEST = (
    "dcbb08ff52d4c5945be973dacee1a11f59c56d19418447eb7ed65a1e0932f9e0"
)
EXPECTED_INCLUDED_DIGEST = (
    "c961cdf320436ad0bfca39e387b9d9b0c7c4cc4dfb20172fddb289ea9110e0de"
)
EXPECTED_STATE_DIGEST = (
    "f4d85a8cfb0a9296ffab974148e0ff12dbe63bdd070d29fc98109de72843b544"
)

FROZEN_SOURCE_SHA256 = {
    "research_lab/validation_harness/magnitude_feasibility_v1/__init__.py": (
        "9e546e53e225f62362be9ed39cab229dc73d6c0d1152768632b8e20f8c207046"
    ),
    "research_lab/validation_harness/magnitude_feasibility_v1/run_feasibility.py": (
        "f5914f0e00076ec786c997d6d49bcbd410beb0e1117f25906e4afdf09cd5b9df"
    ),
    "research_lab/validation_harness/magnitude_feasibility_v1/path_replay.py": (
        "94305b454f6c301a47592733452c5088efbc181ecfd0d31dc2d408d2b135984f"
    ),
    "research_lab/validation_harness/magnitude_feasibility_v1/report.py": (
        "9ba1f5a80fad2ca47e43fe2203a37db0cc91129eea62a09bfda064e3cd624986"
    ),
    "research_lab/validation_harness/alpha_discovery_v1/__init__.py": (
        "b416e1bb9250722c5da17bf8d15a1d1dd8d08eecf6f6896516855e7bb6a4945b"
    ),
    "research_lab/validation_harness/alpha_discovery_v1/cost_horizon_adapter.py": (
        "4200d0aa9646b0290d51ede76bb3556297c2a4d791123337db8ea5bb35ea929f"
    ),
    "research_lab/validation_harness/alpha_discovery_v1/dataset_panel.py": (
        "d3649d73a1748be095bd929089504368821335417089a07dfb5d4ef2ae1ecdc1"
    ),
    "research_lab/validation_harness/alpha_discovery_v1/metrics_core.py": (
        "326a2d068f00b617fda8bf4aa80d7222793637039db959a68b3d5c28235e7c7e"
    ),
    "research_lab/validation_harness/alpha_discovery_v1/regime_panel.py": (
        "03d890a0ec9b81817776d18ca9cf37f06ec48ae15d62c707893735d057d3ceb8"
    ),
}
PRE_RUN_REVIEW_REL = Path(
    "docs/arch/magnitude_feasibility_v1/"
    "ProductionPublicCorrectionImplementationReviewV2_3.json"
)
IMPLEMENTATION_REQUIRED_FILES = (
    PLAN_REL,
    CONTRACT_REL,
    CARD_REL,
    OPERATOR_SEAL_REL,
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "ProductionPublicCorrectionIndependentReviewV2_3.json"
    ),
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "ProductionPublicCorrectionClaudeReviewV2_3.json"
    ),
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "ProductionPublicCorrectionDeltaReviewV2_3.json"
    ),
    PRE_RUN_REVIEW_REL,
    Path(
        "docs/arch/magnitude_feasibility_v1/"
        "MagnitudeFeasibilityContractV1.yaml"
    ),
    Path("docs/arch/contracts/MarketRegimeV1.yaml"),
    Path("docs/arch/contracts/CostModelV1.yaml"),
    BASE_MANIFEST_REL,
    FINALITY_LEDGER_REL,
    FINALITY_EXPOSURE_REL,
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "finality_audit_v2_2/finality_summary.json"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "finality_audit_v2_2/independent_recalc.json"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "finality_audit_v2_2/signed_report.json"
    ),
    OLD_RUN_REL / "attempt_ledger.parquet",
    OLD_RUN_REL / "paired_outcomes.parquet",
    OLD_RUN_REL / "signed_report.json",
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "correction_v2_3.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "create_correction_implementation_seal_v2_3.py"
    ),
    Path(
        "research_lab/validation_harness/magnitude_feasibility_v1/"
        "tests/test_correction_v2_3.py"
    ),
    *(Path(relative) for relative in FROZEN_SOURCE_SHA256),
)

OVERLAY_DECIMAL_FIELDS = (
    "open",
    "high",
    "low",
    "close",
    "volume",
    "quote_volume",
    "taker_buy_base",
    "taker_buy_quote",
)
OHLCV_FIELDS = ("open", "high", "low", "close", "volume")
OVERLAY_SCHEMA = pa.schema(
    [
        ("symbol", pa.string()),
        ("timeframe", pa.string()),
        ("open_time", pa.int64()),
        ("is_path", pa.bool_()),
        ("is_funding_mark", pa.bool_()),
        *[(name, pa.string()) for name in OVERLAY_DECIMAL_FIELDS],
        ("close_time", pa.int64()),
        ("trade_count", pa.int64()),
        ("source", pa.string()),
        ("request_id", pa.string()),
        ("raw_sha256", pa.string()),
        ("stamp", pa.string()),
    ]
)
EXPOSURE_SCHEMA = pa.schema(
    [
        ("cohort", pa.string()),
        ("symbol", pa.string()),
        ("decision_time", pa.int64()),
        ("path_exposed", pa.bool_()),
        ("funding_mark_exposed", pa.bool_()),
        ("stamp", pa.string()),
    ]
)


class CorrectionContractError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise CorrectionContractError(f"JSON object required: {path}")
    return value


def _verify_canonical_signature(
    payload: Mapping[str, Any], *, label: str
) -> None:
    unsigned = dict(payload)
    signature = unsigned.pop("signature", None)
    if not isinstance(signature, Mapping):
        raise CorrectionContractError(f"{label} signature missing")
    expected = signature.get("value")
    if expected != canonical_sha256(unsigned):
        raise CorrectionContractError(f"{label} canonical signature drift")


def _verify_exact_file(root: Path, relative: Path, expected: str) -> None:
    path = root / relative
    if not path.is_file():
        raise CorrectionContractError(f"required file missing: {relative}")
    actual = sha256_file(path)
    if actual != expected:
        raise CorrectionContractError(
            f"file hash drift: {relative} expected={expected} actual={actual}"
        )


def verify_operator_scope(root: Path) -> dict[str, Any]:
    root = root.resolve()
    _verify_exact_file(root, CONTRACT_REL, EXPECTED_CONTRACT_SHA256)
    _verify_exact_file(root, CARD_REL, EXPECTED_CARD_SHA256)
    _verify_exact_file(root, PLAN_REL, EXPECTED_PLAN_SHA256)
    _verify_exact_file(root, OPERATOR_SEAL_REL, EXPECTED_OPERATOR_SEAL_SHA256)
    _verify_exact_file(
        root, FINALITY_LEDGER_REL, EXPECTED_FINALITY_LEDGER_SHA256
    )
    _verify_exact_file(root, FINALITY_EXPOSURE_REL, EXPECTED_EXPOSURE_SHA256)
    _verify_exact_file(
        root, BASE_MANIFEST_REL, EXPECTED_BASE_MANIFEST_SHA256
    )
    _verify_exact_file(
        root,
        OLD_RUN_REL / "attempt_ledger.parquet",
        EXPECTED_OLD_ATTEMPT_SHA256,
    )
    _verify_exact_file(
        root,
        OLD_RUN_REL / "paired_outcomes.parquet",
        EXPECTED_OLD_PAIRED_SHA256,
    )
    _verify_exact_file(
        root,
        OLD_RUN_REL / "signed_report.json",
        EXPECTED_OLD_REPORT_SHA256,
    )
    for relative, expected in FROZEN_SOURCE_SHA256.items():
        _verify_exact_file(root, Path(relative), expected)

    contract = yaml.safe_load((root / CONTRACT_REL).read_text(encoding="utf-8"))
    card = yaml.safe_load((root / CARD_REL).read_text(encoding="utf-8"))
    seal = load_json(root / OPERATOR_SEAL_REL)
    if (
        contract.get("schema_version")
        != "ProductionPublicCorrectionContractV2_3"
        or contract.get("status") != "COUNTERSIGNED_AWAITING_OPERATOR_SEAL"
        or contract.get("authority") != AUTHORITY
        or contract.get("stamp") != STAMP
    ):
        raise CorrectionContractError("correction contract status drift")
    if (
        card.get("schema_version") != "ProductionPublicCorrectionCardV2_3"
        or card.get("status") != "COUNTERSIGNED_AWAITING_OPERATOR_SEAL"
        or card.get("authority") != AUTHORITY
        or card.get("stamp") != STAMP
    ):
        raise CorrectionContractError("correction card status drift")
    if (
        seal.get("status")
        != "OPERATOR_SEALED_FOR_ONE_OFFLINE_CORRECTED_RUN1_REDERIVATION"
        or seal.get("authority") != AUTHORITY
        or seal.get("stamp") != STAMP
    ):
        raise CorrectionContractError("operator seal status drift")
    _verify_canonical_signature(seal, label="operator seal")
    sealed = seal.get("sealed_artifacts")
    required = {
        PLAN_REL.as_posix(): EXPECTED_PLAN_SHA256,
        CONTRACT_REL.as_posix(): EXPECTED_CONTRACT_SHA256,
        CARD_REL.as_posix(): EXPECTED_CARD_SHA256,
    }
    if not isinstance(sealed, Mapping) or any(
        sealed.get(path) != digest for path, digest in required.items()
    ):
        raise CorrectionContractError("operator seal artifact binding drift")
    return contract


def verify_implementation_seal(
    root: Path, expected_seal_sha256: str
) -> dict[str, Any]:
    root = root.resolve()
    if not expected_seal_sha256:
        raise CorrectionContractError("implementation seal SHA is required")
    path = root / IMPLEMENTATION_SEAL_REL
    _verify_exact_file(root, IMPLEMENTATION_SEAL_REL, expected_seal_sha256)
    seal = load_json(path)
    if (
        seal.get("schema_version")
        != "ProductionPublicCorrectionImplementationSealV2_3"
        or seal.get("status") != "FROZEN_BEFORE_CORRECTED_COMPUTE"
        or seal.get("authority") != AUTHORITY
        or seal.get("stamp") != STAMP
        or seal.get("operator_seal_sha256")
        != EXPECTED_OPERATOR_SEAL_SHA256
    ):
        raise CorrectionContractError("implementation seal status drift")
    _verify_canonical_signature(seal, label="implementation seal")
    files = seal.get("files")
    if not isinstance(files, Mapping):
        raise CorrectionContractError("implementation seal file map missing")
    for relative, expected in files.items():
        _verify_exact_file(root, Path(relative), str(expected))
    required = {path.as_posix() for path in IMPLEMENTATION_REQUIRED_FILES}
    missing = sorted(required - set(files))
    if missing:
        raise CorrectionContractError(
            f"implementation seal required-file floor missing: {missing}"
        )
    expected_dependencies = {
        "python": platform.python_version(),
        "numpy": importlib.metadata.version("numpy"),
        "pandas": importlib.metadata.version("pandas"),
        "pyarrow": importlib.metadata.version("pyarrow"),
        "pyyaml": importlib.metadata.version("pyyaml"),
    }
    if seal.get("runtime_dependencies") != expected_dependencies:
        raise CorrectionContractError(
            "implementation seal runtime dependency drift"
        )
    return seal


def _strict_json_object(
    raw: Any, *, expected_fields: Sequence[str], label: str
) -> dict[str, Any]:
    if not isinstance(raw, str):
        raise CorrectionContractError(f"{label} must be a JSON string")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CorrectionContractError(f"{label} invalid JSON") from exc
    if not isinstance(value, dict) or set(value) != set(expected_fields):
        raise CorrectionContractError(
            f"{label} fields drift: expected={sorted(expected_fields)} "
            f"actual={sorted(value) if isinstance(value, dict) else type(value)}"
        )
    return value


def _strict_decimal_string(value: Any, *, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise CorrectionContractError(f"{label} must be a non-empty string")
    from decimal import Decimal, InvalidOperation

    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise CorrectionContractError(f"{label} invalid decimal") from exc
    if not parsed.is_finite():
        raise CorrectionContractError(f"{label} must be finite")
    return value


def parse_ledger_overlay_row(row: Mapping[str, Any]) -> dict[str, Any]:
    required = {
        "symbol",
        "timeframe",
        "open_time",
        "is_path",
        "is_funding_mark",
        "old_ohlcv",
        "final_ohlcv",
        "old_close_time",
        "final_close_time",
        "old_quote_volume",
        "final_quote_volume",
        "old_trade_count",
        "final_trade_count",
        "old_taker_buy_base",
        "final_taker_buy_base",
        "old_taker_buy_quote",
        "final_taker_buy_quote",
        "classification",
        "source",
        "request_id",
        "raw_sha256",
        "stamp",
    }
    missing = required - set(row)
    if missing:
        raise CorrectionContractError(f"finality ledger fields missing: {missing}")
    if row["classification"] != "PROVISIONAL_MONOTONIC":
        raise CorrectionContractError("overlay row is not PROVISIONAL_MONOTONIC")
    if row["stamp"] != STAMP:
        raise CorrectionContractError("finality ledger stamp drift")
    old_ohlcv = _strict_json_object(
        row["old_ohlcv"], expected_fields=OHLCV_FIELDS, label="old_ohlcv"
    )
    final_ohlcv = _strict_json_object(
        row["final_ohlcv"], expected_fields=OHLCV_FIELDS, label="final_ohlcv"
    )
    old = {
        **old_ohlcv,
        "close_time": row["old_close_time"],
        "quote_volume": row["old_quote_volume"],
        "trade_count": row["old_trade_count"],
        "taker_buy_base": row["old_taker_buy_base"],
        "taker_buy_quote": row["old_taker_buy_quote"],
    }
    final = {
        **final_ohlcv,
        "close_time": row["final_close_time"],
        "quote_volume": row["final_quote_volume"],
        "trade_count": row["final_trade_count"],
        "taker_buy_base": row["final_taker_buy_base"],
        "taker_buy_quote": row["final_taker_buy_quote"],
    }
    for side_name, side in (("old", old), ("final", final)):
        for field in OVERLAY_DECIMAL_FIELDS:
            side[field] = _strict_decimal_string(
                side[field], label=f"{side_name}_{field}"
            )
        for field in ("close_time", "trade_count"):
            value = side[field]
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise CorrectionContractError(
                    f"{side_name}_{field} must be an integer"
                )
            side[field] = int(value)
    symbol = row["symbol"]
    timeframe = row["timeframe"]
    open_time = row["open_time"]
    if (
        not isinstance(symbol, str)
        or not symbol
        or timeframe not in {"15m", "1h"}
        or isinstance(open_time, bool)
        or not isinstance(open_time, (int, np.integer))
    ):
        raise CorrectionContractError("overlay identity invalid")
    is_path = row["is_path"]
    is_mark = row["is_funding_mark"]
    if not isinstance(is_path, (bool, np.bool_)) or not isinstance(
        is_mark, (bool, np.bool_)
    ):
        raise CorrectionContractError("overlay role flags must be boolean")
    if not bool(is_path) and not bool(is_mark):
        raise CorrectionContractError("overlay row has no sealed role")
    if bool(is_mark) and final["close_time"] != old["close_time"]:
        raise CorrectionContractError(
            "funding-mark overlay cannot change close_time"
        )
    for field in ("source", "request_id", "raw_sha256"):
        if not isinstance(row[field], str) or not row[field]:
            raise CorrectionContractError(f"overlay provenance invalid: {field}")
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "open_time": int(open_time),
        "is_path": bool(is_path),
        "is_funding_mark": bool(is_mark),
        "old": old,
        "final": final,
        "source": row["source"],
        "request_id": row["request_id"],
        "raw_sha256": row["raw_sha256"],
    }


def _load_frozen_klines_with_taker(
    data_root: Path,
    symbol: str,
    timeframe: str,
    start_ms: int,
    end_exclusive_ms: int,
) -> pd.DataFrame:
    paths = sorted(
        (
            data_root
            / "klines"
            / f"symbol={symbol}"
            / f"timeframe={timeframe}"
        ).glob("year=*/month=*/data.parquet")
    )
    required = [
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "close_time",
        "quote_volume",
        "trade_count",
        "taker_buy_base",
        "taker_buy_quote",
    ]
    frames: list[pd.DataFrame] = []
    for path in paths:
        available = set(pq.ParquetFile(path).schema_arrow.names)
        missing = set(required) - available
        if missing:
            raise CorrectionContractError(
                f"base kline fields missing: {path} {sorted(missing)}"
            )
        frames.append(
            pq.ParquetFile(path).read(columns=required).to_pandas()
        )
    if not frames:
        return pd.DataFrame(columns=required)
    frame = pd.concat(frames, ignore_index=True)
    for field in OVERLAY_DECIMAL_FIELDS:
        frame[field] = pd.to_numeric(frame[field], errors="raise")
    frame["open_time"] = pd.to_numeric(
        frame["open_time"], errors="raise"
    ).astype("int64")
    frame["close_time"] = pd.to_numeric(
        frame["close_time"], errors="raise"
    ).astype("int64")
    frame["trade_count"] = pd.to_numeric(
        frame["trade_count"], errors="raise"
    ).astype("int64")
    frame = frame[
        (frame["open_time"] >= start_ms)
        & (frame["open_time"] < end_exclusive_ms)
        & (frame["close_time"] < end_exclusive_ms)
    ].sort_values(["open_time", "close_time"])
    return frame.drop_duplicates("open_time", keep="last").reset_index(drop=True)


def _decimal_equal(left: Any, right: str) -> bool:
    from decimal import Decimal

    return Decimal(str(left)) == Decimal(right)


def build_overlay(
    root: Path, contract: Mapping[str, Any]
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    root = root.resolve()
    table = pq.read_table(root / FINALITY_LEDGER_REL)
    frame = table.to_pandas()
    selected = frame[frame["classification"].eq("PROVISIONAL_MONOTONIC")]
    if len(selected) != 452:
        raise CorrectionContractError(
            f"overlay count drift: expected=452 actual={len(selected)}"
        )
    records = [parse_ledger_overlay_row(row) for row in selected.to_dict("records")]
    keys = [
        (item["symbol"], item["timeframe"], item["open_time"])
        for item in records
    ]
    if len(set(keys)) != 452:
        raise CorrectionContractError("overlay keys are not unique")
    role_counts = Counter(
        "both"
        if row["is_path"] and row["is_funding_mark"]
        else ("path_only" if row["is_path"] else "funding_mark_only")
        for row in records
    )
    expected_roles = {"path_only": 206, "funding_mark_only": 243, "both": 3}
    if dict(role_counts) != expected_roles:
        raise CorrectionContractError(
            f"overlay role drift: {dict(role_counts)}"
        )

    data_start = int(
        pd.Timestamp(contract["data"]["start"]).timestamp() * 1000
    )
    data_end = int(
        pd.Timestamp(contract["data"]["as_of_exclusive"]).timestamp() * 1000
    )
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(
            (record["symbol"], record["timeframe"]), []
        ).append(record)
    for (symbol, timeframe), group in grouped.items():
        base = _load_frozen_klines_with_taker(
            root / BASE_SNAPSHOT_REL,
            symbol,
            timeframe,
            data_start,
            data_end,
        ).set_index("open_time", drop=False)
        for record in group:
            key = record["open_time"]
            if key not in base.index:
                raise CorrectionContractError(
                    f"overlay base key missing: {symbol} {timeframe} {key}"
                )
            old = record["old"]
            base_row = base.loc[key]
            for field in OVERLAY_DECIMAL_FIELDS:
                if not _decimal_equal(base_row[field], old[field]):
                    raise CorrectionContractError(
                        f"overlay old-side mismatch: {symbol} {timeframe} "
                        f"{key} {field}"
                    )
            for field in ("close_time", "trade_count"):
                if int(base_row[field]) != int(old[field]):
                    raise CorrectionContractError(
                        f"overlay old-side mismatch: {symbol} {timeframe} "
                        f"{key} {field}"
                    )

    flattened = []
    overlay_map: dict[str, dict[str, Any]] = {}
    for record in sorted(records, key=lambda x: keys_for_overlay(x)):
        flat = {
            "symbol": record["symbol"],
            "timeframe": record["timeframe"],
            "open_time": record["open_time"],
            "is_path": record["is_path"],
            "is_funding_mark": record["is_funding_mark"],
            **record["final"],
            "source": record["source"],
            "request_id": record["request_id"],
            "raw_sha256": record["raw_sha256"],
            "stamp": STAMP,
        }
        flattened.append(flat)
        overlay_map[_overlay_map_key(record)] = record
    overlay = pa.Table.from_pylist(flattened, schema=OVERLAY_SCHEMA).to_pandas()
    return overlay, overlay_map


def keys_for_overlay(row: Mapping[str, Any]) -> tuple[str, str, int]:
    return str(row["symbol"]), str(row["timeframe"]), int(row["open_time"])


def _overlay_map_key(row: Mapping[str, Any]) -> str:
    return "\x1f".join(map(str, keys_for_overlay(row)))


def apply_role_scoped_overlay(
    base: pd.DataFrame,
    overlay_map: Mapping[str, Mapping[str, Any]],
    *,
    symbol: str,
    timeframe: str,
    role: str,
) -> pd.DataFrame:
    if role not in {"outcome_path", "funding_mark_price"}:
        if role in {
            "symbol_enumeration",
            "membership",
            "anchor",
            "regime",
        }:
            return base.copy()
        raise CorrectionContractError(f"unapproved composite role: {role}")
    result = base.copy()
    if result.empty:
        return result
    index = {
        int(value): idx
        for idx, value in zip(result.index, result["open_time"], strict=True)
    }
    for key, record in overlay_map.items():
        if record["symbol"] != symbol or record["timeframe"] != timeframe:
            continue
        if role == "outcome_path" and not record["is_path"]:
            continue
        if role == "funding_mark_price" and not record["is_funding_mark"]:
            continue
        open_time = int(record["open_time"])
        if open_time not in index:
            raise CorrectionContractError(
                f"overlay key absent from base compute frame: {key}"
            )
        target = index[open_time]
        final = record["final"]
        for field in (
            "open",
            "high",
            "low",
            "close",
            "volume",
            "quote_volume",
            "trade_count",
            "taker_buy_base",
            "taker_buy_quote",
            "close_time",
        ):
            if field in result.columns:
                value: float | int
                if field == "close_time":
                    value = int(final[field])
                else:
                    value = float(final[field])
                result.at[target, field] = value
    for field in (
        "open",
        "high",
        "low",
        "close",
        "volume",
        "quote_volume",
        "trade_count",
        "taker_buy_base",
        "taker_buy_quote",
    ):
        if field in result.columns:
            result[field] = pd.to_numeric(result[field], errors="raise").astype(
                "float64"
            )
    result["open_time"] = result["open_time"].astype("int64")
    result["close_time"] = result["close_time"].astype("int64")
    return result.sort_values("open_time").reset_index(drop=True)


@contextlib.contextmanager
def _frozen_replay_role_adapter(
    run_module: Any,
    frozen_replay: Any,
    funding_mark_views: Mapping[str, pd.DataFrame],
) -> Iterator[None]:
    original = run_module.replay_side

    def role_scoped_replay_side(
        *,
        symbol: str,
        side: str,
        decision_time: int,
        path: pd.DataFrame,
        funding: pd.DataFrame,
        one_hour: pd.DataFrame,
        bar_ms: int,
    ) -> Any:
        del one_hour
        if symbol not in funding_mark_views:
            raise CorrectionContractError(
                f"funding-mark view missing for {symbol}"
            )
        return frozen_replay(
            symbol=symbol,
            side=side,
            decision_time=decision_time,
            path=path,
            funding=funding,
            one_hour=funding_mark_views[symbol],
            bar_ms=bar_ms,
        )

    run_module.replay_side = role_scoped_replay_side
    try:
        yield
    finally:
        run_module.replay_side = original


def ordered_jsonl_digest(
    frame: pd.DataFrame,
    fields: Sequence[str],
    *,
    included_only: bool = False,
) -> str:
    view = frame
    if included_only:
        view = view[view["included"].astype(bool)]
    view = view.sort_values(
        ["cohort", "symbol", "decision_time"], kind="mergesort"
    )
    digest = hashlib.sha256()
    for row in view[list(fields)].itertuples(index=False, name=None):
        values = []
        for field, value in zip(fields, row, strict=True):
            if pd.isna(value):
                values.append(None)
            elif field == "decision_time":
                values.append(int(value))
            elif field == "included":
                values.append(bool(value))
            else:
                values.append(value)
        digest.update(
            json.dumps(
                values,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8")
        )
        digest.update(b"\n")
    return digest.hexdigest()


def verify_attempt_digests(frame: pd.DataFrame) -> dict[str, str]:
    required = {
        "cohort",
        "symbol",
        "decision_time",
        "included",
        "exclusion_reason",
        "market_regime",
    }
    missing = required - set(frame)
    if missing:
        raise CorrectionContractError(f"attempt fields missing: {missing}")
    values = {
        "attempt_identity": ordered_jsonl_digest(
            frame, ("cohort", "symbol", "decision_time")
        ),
        "included_identity": ordered_jsonl_digest(
            frame,
            ("cohort", "symbol", "decision_time"),
            included_only=True,
        ),
        "attempt_state": ordered_jsonl_digest(
            frame,
            (
                "cohort",
                "symbol",
                "decision_time",
                "included",
                "exclusion_reason",
                "market_regime",
            ),
        ),
    }
    expected = {
        "attempt_identity": EXPECTED_ATTEMPT_DIGEST,
        "included_identity": EXPECTED_INCLUDED_DIGEST,
        "attempt_state": EXPECTED_STATE_DIGEST,
    }
    if values != expected:
        raise CorrectionContractError(
            f"attempt digest drift: expected={expected} actual={values}"
        )
    if len(frame) != 727201 or int(frame["included"].astype(bool).sum()) != 469460:
        raise CorrectionContractError("attempt population count drift")
    return values


def _identity_tuples(frame: pd.DataFrame) -> list[tuple[str, str, int]]:
    return [
        (str(row.cohort), str(row.symbol), int(row.decision_time))
        for row in frame[
            ["cohort", "symbol", "decision_time"]
        ].itertuples(index=False)
    ]


def derive_exposure(
    root: Path,
    old_attempts: pd.DataFrame,
    overlay_map: Mapping[str, Mapping[str, Any]],
    *,
    data_start_ms: int,
    data_end_ms: int,
) -> pd.DataFrame:
    from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
        ExplicitBounds,
        load_funding,
        load_klines,
    )

    bounds = ExplicitBounds(data_start_ms, data_end_ms)
    result = _derive_exposure_from_frames(
        old_attempts,
        overlay_map,
        funding_loader=lambda symbol: load_funding(
            root / BASE_SNAPSHOT_REL, symbol, bounds
        ).frame,
        one_hour_loader=lambda symbol: load_klines(
            root / BASE_SNAPSHOT_REL, symbol, "1h", bounds
        ).frame,
    )
    counts = {
        "path_only": int(
            (result["path_exposed"] & ~result["funding_mark_exposed"]).sum()
        ),
        "funding_mark_only": int(
            (~result["path_exposed"] & result["funding_mark_exposed"]).sum()
        ),
        "both": int(
            (result["path_exposed"] & result["funding_mark_exposed"]).sum()
        ),
    }
    if len(result) != 5050 or counts != {
        "path_only": 105,
        "funding_mark_only": 4842,
        "both": 103,
    }:
        raise CorrectionContractError(
            f"derived exposure drift: rows={len(result)} roles={counts}"
        )

    sealed = pq.read_table(root / FINALITY_EXPOSURE_REL).to_pandas()
    sealed = sealed[
        (sealed["path__provisional_monotonic_count"] > 0)
        | (sealed["funding_mark__provisional_monotonic_count"] > 0)
    ].copy()
    sealed["path_exposed"] = (
        sealed["path__provisional_monotonic_count"] > 0
    )
    sealed["funding_mark_exposed"] = (
        sealed["funding_mark__provisional_monotonic_count"] > 0
    )
    sealed = sealed[
        [
            "cohort",
            "symbol",
            "decision_time",
            "path_exposed",
            "funding_mark_exposed",
        ]
    ].sort_values(["cohort", "symbol", "decision_time"]).reset_index(drop=True)
    comparable = result.drop(columns=["stamp"])
    if not comparable.equals(sealed):
        raise CorrectionContractError(
            "recomputed exposure differs from sealed V2.2 exposure"
        )
    return result


def _derive_exposure_from_frames(
    attempts_frame: pd.DataFrame,
    overlay_map: Mapping[str, Mapping[str, Any]],
    *,
    funding_loader: Any,
    one_hour_loader: Any,
) -> pd.DataFrame:
    attempts = attempts_frame[attempts_frame["included"].astype(bool)][
        ["cohort", "symbol", "decision_time"]
    ].copy()
    rules = {
        "15m_to_1h": ("15m", 900_000, 3_600_000),
        "1h_to_4h": ("1h", 3_600_000, 14_400_000),
    }
    role_by_identity: dict[tuple[str, str, int], list[bool]] = {}
    overlay_keys = {
        keys_for_overlay(record): record for record in overlay_map.values()
    }
    for cohort, (timeframe, step_ms, _) in rules.items():
        cohort_rows = attempts[attempts["cohort"].eq(cohort)]
        for row in cohort_rows.itertuples(index=False):
            identity = (cohort, str(row.symbol), int(row.decision_time))
            flags = role_by_identity.setdefault(identity, [False, False])
            for offset in range(4):
                key = (
                    str(row.symbol),
                    timeframe,
                    int(row.decision_time) + 1 + offset * step_ms,
                )
                record = overlay_keys.get(key)
                if record is not None and record["is_path"]:
                    flags[0] = True

    for cohort, (_, _, horizon_ms) in rules.items():
        cohort_rows = attempts[attempts["cohort"].eq(cohort)]
        for symbol, group in cohort_rows.groupby("symbol", sort=False):
            funding = funding_loader(str(symbol))
            if funding.empty:
                continue
            one_hour = one_hour_loader(str(symbol))
            funding_times = funding["timestamp"].to_numpy(dtype="int64")
            close_times = one_hour["close_time"].to_numpy(dtype="int64")
            open_times = one_hour["open_time"].to_numpy(dtype="int64")
            for row in group.itertuples(index=False):
                identity = (cohort, str(symbol), int(row.decision_time))
                flags = role_by_identity.setdefault(identity, [False, False])
                entry = int(row.decision_time) + 1
                lo = int(np.searchsorted(funding_times, entry, side="right"))
                hi = int(
                    np.searchsorted(
                        funding_times,
                        entry + horizon_ms - 1,
                        side="right",
                    )
                )
                for event_time in funding_times[lo:hi]:
                    mark_index = int(
                        np.searchsorted(
                            close_times, int(event_time), side="right"
                        )
                        - 1
                    )
                    if mark_index < 0:
                        raise CorrectionContractError(
                            "funding mark lacks last-closed 1h row"
                        )
                    key = (str(symbol), "1h", int(open_times[mark_index]))
                    record = overlay_keys.get(key)
                    if record is not None and record["is_funding_mark"]:
                        flags[1] = True

    exposed = [
        {
            "cohort": identity[0],
            "symbol": identity[1],
            "decision_time": identity[2],
            "path_exposed": flags[0],
            "funding_mark_exposed": flags[1],
            "stamp": STAMP,
        }
        for identity, flags in role_by_identity.items()
        if flags[0] or flags[1]
    ]
    table = pa.Table.from_pylist(exposed, schema=EXPOSURE_SCHEMA)
    result = table.to_pandas().sort_values(
        ["cohort", "symbol", "decision_time"]
    ).reset_index(drop=True)
    return result


@contextlib.contextmanager
def network_forbidden() -> Iterator[None]:
    from unittest import mock

    def blocked(*_: Any, **__: Any) -> None:
        raise CorrectionContractError("network access is forbidden")

    class BlockedSocket:
        def __init__(self, *_: Any, **__: Any) -> None:
            blocked()

    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch("socket.socket", BlockedSocket))
        stack.enter_context(mock.patch("socket.create_connection", blocked))
        stack.enter_context(mock.patch("urllib.request.urlopen", blocked))
        stack.enter_context(
            mock.patch("http.client.HTTPConnection.connect", blocked)
        )
        stack.enter_context(
            mock.patch("http.client.HTTPSConnection.connect", blocked)
        )
        try:
            import urllib3.connection
            import urllib3.util.connection

            stack.enter_context(
                mock.patch(
                    "urllib3.util.connection.create_connection", blocked
                )
            )
            stack.enter_context(
                mock.patch("urllib3.connection.create_connection", blocked)
            )
        except ImportError:
            pass
        try:
            import requests.sessions

            stack.enter_context(
                mock.patch("requests.sessions.Session.request", blocked)
            )
        except ImportError:
            pass
        try:
            import httpx

            stack.enter_context(mock.patch("httpx.Client.request", blocked))
            stack.enter_context(
                mock.patch("httpx.AsyncClient.request", blocked)
            )
        except ImportError:
            pass
        yield


@dataclass
class OldOutcomeReadGate:
    compute_complete: bool = False

    def mark_complete(self) -> None:
        self.compute_complete = True

    def read_parquet(self, path: Path) -> pa.Table:
        if not self.compute_complete:
            raise CorrectionContractError(
                "old paired outcomes are unavailable before corrected compute"
            )
        return pq.read_table(path)


def _verify_base_manifest(
    root: Path, used_files: Iterable[Path], contract: Mapping[str, Any]
) -> dict[str, Any]:
    baseline = load_json(root / BASE_MANIFEST_REL)
    spec = contract["data"]["baseline_manifest"]
    if (
        baseline.get("manifest_payload_sha256") != spec["payload_sha256"]
        or baseline.get("file_count") != spec["file_count"]
        or baseline.get("total_bytes") != spec["total_bytes"]
    ):
        raise CorrectionContractError("base snapshot manifest drift")
    index = {entry["path"]: entry for entry in baseline["files"]}
    entries = []
    for path in sorted(set(used_files)):
        relative = path.relative_to(root).as_posix()
        expected = index.get(relative)
        if expected is None:
            raise CorrectionContractError(
                f"used file absent from base manifest: {relative}"
            )
        actual = {
            "path": relative,
            "size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        if actual != expected:
            raise CorrectionContractError(
                f"base snapshot file drift: {relative}"
            )
        entries.append(actual)
    manifest = {
        "schema_version": "ProductionPublicCompositeSnapshotManifestV2_3",
        "stamp": STAMP,
        "authority": AUTHORITY,
        "base_manifest_file_sha256": EXPECTED_BASE_MANIFEST_SHA256,
        "base_manifest_payload_sha256": spec["payload_sha256"],
        "used_base_files": entries,
        "used_base_file_count": len(entries),
    }
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    return manifest


def _load_frozen_compute() -> dict[str, Any]:
    from research_lab.validation_harness.alpha_discovery_v1 import metrics_core
    from research_lab.validation_harness.alpha_discovery_v1.cost_horizon_adapter import (
        verify_frozen_cost_contract,
    )
    from research_lab.validation_harness.alpha_discovery_v1.dataset_panel import (
        ExplicitBounds,
        first_membership_decision_time,
        funding_paths,
        kline_paths,
        list_symbols,
        load_funding,
        load_klines,
    )
    from research_lab.validation_harness.alpha_discovery_v1.regime_panel import (
        apply_regime_labels,
        compute_regime_features,
    )
    from research_lab.validation_harness.magnitude_feasibility_v1 import (
        AS_OF_EXCLUSIVE_MS,
        DATA_START_MS,
    )
    from research_lab.validation_harness.magnitude_feasibility_v1 import (
        run_feasibility,
    )
    from research_lab.validation_harness.magnitude_feasibility_v1.path_replay import (
        replay_side,
    )
    from research_lab.validation_harness.magnitude_feasibility_v1.report import (
        cohort_summary,
    )

    if run_feasibility.replay_side is not replay_side:
        raise CorrectionContractError("frozen replay direct-import drift")
    if run_feasibility.cohort_summary is not cohort_summary:
        raise CorrectionContractError("frozen report direct-import drift")
    if not callable(metrics_core.block_bootstrap_mean_ci):
        raise CorrectionContractError("frozen bootstrap import missing")
    return locals()


def _compute_fresh(
    root: Path,
    contract: Mapping[str, Any],
    overlay_map: Mapping[str, Mapping[str, Any]],
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
    dict[str, Any],
]:
    frozen = _load_frozen_compute()
    run_module = frozen["run_feasibility"]
    frozen["verify_frozen_cost_contract"](root)
    data_root = root / BASE_SNAPSHOT_REL
    bounds = frozen["ExplicitBounds"](
        frozen["DATA_START_MS"], frozen["AS_OF_EXCLUSIVE_MS"]
    )
    symbols = frozen["list_symbols"](data_root, ("1h",))
    loaded: dict[str, dict[str, pd.DataFrame]] = {}
    funding_mark_views: dict[str, pd.DataFrame] = {}
    memberships: dict[str, int] = {}
    used_files: set[Path] = set()
    for symbol in symbols:
        base_one_hour = frozen["load_klines"](
            data_root, symbol, "1h", bounds
        ).frame
        membership = frozen["first_membership_decision_time"](base_one_hour)
        if membership is None:
            continue
        base_fifteen = frozen["load_klines"](
            data_root, symbol, "15m", bounds
        ).frame
        funding = frozen["load_funding"](data_root, symbol, bounds).frame
        loaded[symbol] = {
            "15m": apply_role_scoped_overlay(
                base_fifteen,
                overlay_map,
                symbol=symbol,
                timeframe="15m",
                role="outcome_path",
            ),
            "1h": apply_role_scoped_overlay(
                base_one_hour,
                overlay_map,
                symbol=symbol,
                timeframe="1h",
                role="outcome_path",
            ),
            "funding": funding,
        }
        funding_mark_views[symbol] = apply_role_scoped_overlay(
            base_one_hour,
            overlay_map,
            symbol=symbol,
            timeframe="1h",
            role="funding_mark_price",
        )
        memberships[symbol] = membership
        used_files.update(frozen["kline_paths"](data_root, symbol, "15m"))
        used_files.update(frozen["kline_paths"](data_root, symbol, "1h"))
        used_files.update(frozen["funding_paths"](data_root, symbol))
    symbols = sorted(loaded)

    base_btc4 = frozen["load_klines"](
        data_root, "BTCUSDT", "4h", bounds
    ).frame
    used_files.update(frozen["kline_paths"](data_root, "BTCUSDT", "4h"))
    thresholds_path = (
        root
        / "research_lab/validation_harness/alpha_discovery_v1/outputs/"
        "stage1_round4_rank_symmetry/market_regime_thresholds.json"
    )
    thresholds = load_json(thresholds_path)
    if (
        sha256_file(thresholds_path)
        != contract["regime"]["threshold_file_sha256"]
        or thresholds.get("threshold_payload_sha256")
        != contract["regime"]["threshold_payload_sha256"]
    ):
        raise CorrectionContractError("frozen regime threshold drift")
    regimes = frozen["apply_regime_labels"](
        frozen["compute_regime_features"](base_btc4), thresholds
    )
    composite_manifest = _verify_base_manifest(root, used_files, contract)

    pairs: list[dict[str, Any]] = []
    attempts: list[dict[str, Any]] = []
    summaries: dict[str, Any] = {}
    with _frozen_replay_role_adapter(
        run_module, frozen["replay_side"], funding_mark_views
    ):
        for name, config in contract["cohorts"].items():
            cohort_pairs, cohort_attempts, summary = run_module._run_cohort(
                name=name,
                config=config,
                symbols=symbols,
                loaded=loaded,
                memberships=memberships,
                regimes=regimes,
                contract=contract,
            )
            pairs.extend(cohort_pairs)
            attempts.extend(cohort_attempts)
            summaries[name] = summary
    return pairs, attempts, summaries, composite_manifest


def _arrow_schema_compatible(old: pa.Schema, new: pa.Schema) -> None:
    if old.names != new.names:
        raise CorrectionContractError("Parquet column order drift")
    for old_field, new_field in zip(old, new, strict=True):
        if old_field.type != new_field.type:
            raise CorrectionContractError(
                f"Parquet type drift: {old_field.name} "
                f"{old_field.type} != {new_field.type}"
            )


def _float_bits(value: float) -> bytes:
    if not math.isfinite(value):
        raise CorrectionContractError("NaN or infinity is forbidden")
    return struct.pack(">d", float(value))


def assert_unaffected_arrow_parity(
    old: pa.Table,
    new: pa.Table,
    exposed: set[tuple[str, str, int]],
) -> None:
    _arrow_schema_compatible(old.schema, new.schema)
    identity = ("cohort", "symbol", "decision_time")
    old_rows = {
        (str(row["cohort"]), str(row["symbol"]), int(row["decision_time"])): row
        for row in old.to_pylist()
        if (
            str(row["cohort"]),
            str(row["symbol"]),
            int(row["decision_time"]),
        )
        not in exposed
    }
    new_rows = {
        (str(row["cohort"]), str(row["symbol"]), int(row["decision_time"])): row
        for row in new.to_pylist()
        if (
            str(row["cohort"]),
            str(row["symbol"]),
            int(row["decision_time"]),
        )
        not in exposed
    }
    if old_rows.keys() != new_rows.keys():
        raise CorrectionContractError("unaffected identity set drift")
    types = {field.name: field.type for field in old.schema}
    for key in old_rows:
        left = old_rows[key]
        right = new_rows[key]
        for name in old.schema.names:
            a, b = left[name], right[name]
            if pa.types.is_float64(types[name]):
                if a is None or b is None:
                    if a is not None or b is not None:
                        raise CorrectionContractError(
                            f"unaffected null drift: {key} {name}"
                        )
                elif _float_bits(a) != _float_bits(b):
                    raise CorrectionContractError(
                        f"unaffected IEEE754 drift: {key} {name}"
                    )
            elif a != b:
                raise CorrectionContractError(
                    f"unaffected scalar drift: {key} {name}"
                )


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.write_bytes(
        json.dumps(value, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    )


def _write_corrected_compute(
    temp_run: Path,
    pairs: list[dict[str, Any]],
    attempts: list[dict[str, Any]],
    summaries: Mapping[str, Any],
    manifest: Mapping[str, Any],
    *,
    implementation_seal_sha256: str,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    from research_lab.validation_harness.magnitude_feasibility_v1 import (
        HARNESS_VERSION,
    )
    from research_lab.validation_harness.magnitude_feasibility_v1.run_feasibility import (
        _pair_flat,
    )

    pair_frame = pd.DataFrame([_pair_flat(pair) for pair in pairs])
    attempt_frame = pd.DataFrame(attempts)
    if (
        len(attempt_frame) != 727201
        or int(attempt_frame["included"].astype(bool).sum()) != 469460
    ):
        raise CorrectionContractError("fresh corrected population drift")
    temp_run.mkdir(parents=True)
    pair_path = temp_run / "paired_outcomes.parquet"
    attempt_path = temp_run / "attempt_ledger.parquet"
    manifest_path = temp_run / "dataset_manifest.json"
    pair_frame.to_parquet(pair_path, index=False)
    attempt_frame.to_parquet(attempt_path, index=False)
    _write_json(manifest_path, manifest)
    measurable = [
        value["verdict"]
        for value in summaries.values()
        if value["verdict"] != "INSUFFICIENT_CAPACITY"
    ]
    overall = (
        "MAGNITUDE_PRESENT_SELECTION_UNPROVEN"
        if "MAGNITUDE_PRESENT_SELECTION_UNPROVEN" in measurable
        else ("MAGNITUDE_SCARCE" if measurable else "INSUFFICIENT_CAPACITY")
    )
    report = {
        "schema_version": "MagnitudeFeasibilityCorrectedComputeReportV2_3",
        "harness_version": HARNESS_VERSION,
        "status": "COMPUTE_COMPLETE_NOT_AUTHORITATIVE",
        "stamp": STAMP,
        "authority": AUTHORITY,
        "claim_type": "ORACLE_UPPER_BOUND_NOT_EXECUTABLE",
        "overall_verdict": overall,
        "implementation_seal_sha256": implementation_seal_sha256,
        "cohorts": summaries,
        "artifacts": {
            "attempt_ledger.parquet": sha256_file(attempt_path),
            "paired_outcomes.parquet": sha256_file(pair_path),
            "dataset_manifest.json": sha256_file(manifest_path),
        },
    }
    report["report_payload_sha256"] = canonical_sha256(report)
    report["signature"] = {
        "algorithm": "sha256_canonical_json_excluding_signature",
        "signer": "OpenAI Codex",
        "value": report["report_payload_sha256"],
    }
    _write_json(temp_run / "signed_report.json", report)
    return pair_frame, attempt_frame, report


def _delta_summary(
    old_pairs: pa.Table,
    new_pairs: pa.Table,
    exposure: pd.DataFrame,
) -> dict[str, Any]:
    exposed = set(_identity_tuples(exposure))
    old = old_pairs.to_pandas()
    new = new_pairs.to_pandas()
    identity = ["cohort", "symbol", "decision_time"]
    merged = old.merge(
        new,
        on=identity,
        how="outer",
        suffixes=("_old", "_new"),
        indicator=True,
        validate="one_to_one",
    )
    if not merged["_merge"].eq("both").all():
        raise CorrectionContractError("paired outcome identity drift")
    changed: set[tuple[str, str, int]] = set()
    compare_columns = [name for name in old.columns if name not in identity]
    for row in merged.itertuples(index=False):
        identity_value = (
            str(row.cohort),
            str(row.symbol),
            int(row.decision_time),
        )
        for name in compare_columns:
            left = getattr(row, f"{name}_old")
            right = getattr(row, f"{name}_new")
            if isinstance(left, float) and isinstance(right, float):
                differs = _float_bits(left) != _float_bits(right)
            else:
                differs = left != right
            if differs:
                changed.add(identity_value)
                break
    if not changed.issubset(exposed):
        raise CorrectionContractError(
            "changed paired outcome exists outside sealed exposure"
        )
    transitions: Counter[str] = Counter()
    for side in ("long", "short"):
        for old_value, new_value in zip(
            merged[f"{side}_outcome_old"],
            merged[f"{side}_outcome_new"],
            strict=True,
        ):
            transitions[f"{side}:{old_value}->{new_value}"] += 1
    return {
        "schema_version": "ProductionPublicCorrectedRunDeltaV2_3",
        "stamp": STAMP,
        "authority": AUTHORITY,
        "exposed_attempts": len(exposed),
        "changed_attempts": len(changed),
        "changed_attempts_outside_exposure": 0,
        "outcome_transitions": dict(sorted(transitions.items())),
    }


def run_corrected(
    root: Path, *, implementation_seal_sha256: str
) -> tuple[Path, Path]:
    root = root.resolve()
    verify_operator_scope(root)
    magnitude_contract_path = (
        root
        / "docs/arch/magnitude_feasibility_v1/"
        "MagnitudeFeasibilityContractV1.yaml"
    )
    if sha256_file(magnitude_contract_path) != (
        "f4c1e91cf5e1f0900b4dfff2e041f80dbc8a784be7f794b38ee9c924cf663fb8"
    ):
        raise CorrectionContractError("magnitude contract hash drift")
    contract = load_json(magnitude_contract_path)
    verify_implementation_seal(root, implementation_seal_sha256)
    run_dir = root / CORRECTED_RUN_REL
    package_dir = root / PACKAGE_REL
    temp_run = run_dir.with_name(f"{run_dir.name}.tmp")
    temp_package = package_dir.with_name(f"{package_dir.name}.tmp")
    existing = [
        path
        for path in (run_dir, package_dir, temp_run, temp_package)
        if path.exists()
    ]
    if existing:
        raise CorrectionContractError(
            "corrected output or temporary namespace already exists; "
            "fail-closed manual recovery must inspect and remove only the "
            f"listed V2.3 paths before rerun: {existing}"
        )
    old_gate = OldOutcomeReadGate()
    with network_forbidden():
        overlay, overlay_map = build_overlay(root, contract)
        pairs, attempts, summaries, manifest = _compute_fresh(
            root, contract, overlay_map
        )
        try:
            pair_frame, attempt_frame, compute_report = _write_corrected_compute(
                temp_run,
                pairs,
                attempts,
                summaries,
                manifest,
                implementation_seal_sha256=implementation_seal_sha256,
            )
            fresh_digests = verify_attempt_digests(attempt_frame)
            old_gate.mark_complete()
            old_attempt_table = old_gate.read_parquet(
                root / OLD_RUN_REL / "attempt_ledger.parquet"
            )
            old_attempts = old_attempt_table.to_pandas()
            old_digests = verify_attempt_digests(old_attempts)
            old_pairs = old_gate.read_parquet(
                root / OLD_RUN_REL / "paired_outcomes.parquet"
            )
            data_start = int(
                pd.Timestamp(contract["data"]["start"]).timestamp() * 1000
            )
            data_end = int(
                pd.Timestamp(
                    contract["data"]["as_of_exclusive"]
                ).timestamp()
                * 1000
            )
            exposure = derive_exposure(
                root,
                attempt_frame,
                overlay_map,
                data_start_ms=data_start,
                data_end_ms=data_end,
            )
            new_pairs = pq.read_table(temp_run / "paired_outcomes.parquet")
            exposed_set = set(_identity_tuples(exposure))
            assert_unaffected_arrow_parity(old_pairs, new_pairs, exposed_set)
            new_attempt_table = pq.read_table(temp_run / "attempt_ledger.parquet")
            assert_unaffected_arrow_parity(
                old_attempt_table, new_attempt_table, exposed_set
            )
            delta = _delta_summary(old_pairs, new_pairs, exposure)
            temp_package.mkdir(parents=True)
            overlay_path = temp_package / "correction_overlay.parquet"
            pq.write_table(
                pa.Table.from_pandas(
                    overlay, schema=OVERLAY_SCHEMA, preserve_index=False
                ),
                overlay_path,
                compression="zstd",
            )
            exposure_path = temp_package / "exposed_attempt_identities.parquet"
            pq.write_table(
                pa.Table.from_pandas(
                    exposure, schema=EXPOSURE_SCHEMA, preserve_index=False
                ),
                exposure_path,
                compression="zstd",
            )
            overlay_manifest = {
                "schema_version": "ProductionPublicCorrectionOverlayManifestV2_3",
                "stamp": STAMP,
                "authority": AUTHORITY,
                "overlay_file_sha256": sha256_file(overlay_path),
                "overlay_rows": 452,
                "ordered_content_sha256": hashlib.sha256(
                    b"".join(
                        canonical_json_bytes(
                            [row.symbol, row.timeframe, int(row.open_time)]
                        )
                        + b"\n"
                        for row in overlay.sort_values(
                            ["symbol", "timeframe", "open_time"]
                        ).itertuples(index=False)
                    )
                ).hexdigest(),
                "finality_ledger_sha256": EXPECTED_FINALITY_LEDGER_SHA256,
            }
            overlay_manifest["manifest_payload_sha256"] = canonical_sha256(
                overlay_manifest
            )
            _write_json(
                temp_package / "correction_overlay_manifest.json",
                overlay_manifest,
            )
            composite_manifest = dict(manifest)
            composite_manifest.update(
                {
                    "overlay_file_sha256": sha256_file(overlay_path),
                    "overlay_ordered_content_sha256": overlay_manifest[
                        "ordered_content_sha256"
                    ],
                    "overlay_key_count": 452,
                    "finality_ledger_sha256": EXPECTED_FINALITY_LEDGER_SHA256,
                    "composite_reader_source_sha256": sha256_file(
                        Path(__file__)
                    ),
                }
            )
            composite_manifest["manifest_payload_sha256"] = canonical_sha256(
                {
                    key: value
                    for key, value in composite_manifest.items()
                    if key != "manifest_payload_sha256"
                }
            )
            _write_json(
                temp_package / "composite_snapshot_manifest.json",
                composite_manifest,
            )
            precompute = {
                "schema_version": "ProductionPublicCorrectionPrecomputeV2_3",
                "stamp": STAMP,
                "authority": AUTHORITY,
                "overlay_rows": 452,
                "exposed_attempts": 5050,
                "exposure_role_counts": {
                    "path_only": 105,
                    "funding_mark_only": 4842,
                    "both": 103,
                },
                "old_attempt_digests": old_digests,
                "fresh_attempt_digests": fresh_digests,
                "network_access": "FORBIDDEN",
            }
            _write_json(temp_package / "precompute_verification.json", precompute)
            _write_json(temp_package / "corrected_run_delta.json", delta)
            result_summary = {
                "schema_version": "ProductionPublicCorrectedRunResultSummaryV2_3",
                "stamp": STAMP,
                "authority": AUTHORITY,
                "status": "COMPUTE_COMPLETE_AWAITING_INDEPENDENT_RECALC",
                "authoritative_correction_verdict": False,
                "corrected_run_compute_report_file_sha256": sha256_file(
                    temp_run / "signed_report.json"
                ),
                "corrected_attempt_ledger_file_sha256": sha256_file(
                    temp_run / "attempt_ledger.parquet"
                ),
                "corrected_paired_outcomes_file_sha256": sha256_file(
                    temp_run / "paired_outcomes.parquet"
                ),
                "corrected_run_delta_file_sha256": sha256_file(
                    temp_package / "corrected_run_delta.json"
                ),
                "overall_verdict": compute_report["overall_verdict"],
            }
            result_summary["summary_payload_sha256"] = canonical_sha256(
                result_summary
            )
            _write_json(
                temp_package / "corrected_run_result_summary.json",
                result_summary,
            )
            os.replace(temp_run, run_dir)
            try:
                os.replace(temp_package, package_dir)
            except Exception:
                shutil.rmtree(run_dir, ignore_errors=True)
                raise
        except Exception:
            shutil.rmtree(temp_run, ignore_errors=True)
            shutil.rmtree(temp_package, ignore_errors=True)
            raise
    return run_dir, package_dir


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--implementation-seal-sha256", required=True)
    args = parser.parse_args()
    run_dir, package_dir = run_corrected(
        args.root,
        implementation_seal_sha256=args.implementation_seal_sha256,
    )
    print(
        json.dumps(
            {"corrected_run": str(run_dir), "package": str(package_dir)},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
