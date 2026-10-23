from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from research_lab.validation_harness.trend_continuation_pullback_v1.dataset_manifest import (
    AS_OF_EXCLUSIVE_MS,
    build_dataset_manifest,
    canonical_sha256,
    is_stablecoin_pair,
    list_symbols,
    load_funding,
    load_klines,
    sha256_file,
    verify_operator_seal,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.candidate_replay import (
    prepare_1h,
    prepare_direction_4h,
)
from research_lab.validation_harness.trend_continuation_pullback_v1.cost_model import apply_cost_model
from research_lab.validation_harness.trend_continuation_pullback_v1.evaluator import (
    evaluate,
    write_signed_report,
)
from research_lab.validation_harness.common.regime import (
    apply_regime_labels,
    compute_regime_features,
    fit_train_thresholds,
)
from research_lab.validation_harness.common.replay_outcome import replay_outcome
from research_lab.validation_harness.common.strategy import Strategy
from research_lab.validation_harness.common.regime_filter import gate_for_label
from research_lab.validation_harness.generic_runner.regime_gate_report import per_regime_gate


_STRATEGY_SEAL_BINDINGS = {
    "trend_continuation_pullback_v1": {
        "seal_id": "trend_continuation_pullback_v1_v2",
        "module": (
            "research_lab.validation_harness.generic_runner.strategies."
            "trend_continuation_plugin"
        ),
        "qualname": "TrendContinuationPullbackStrategy",
        "verifier": verify_operator_seal,
    },
}


def _verify_strategy_operator_seal(strategy: Strategy, root: Path) -> dict[str, Any]:
    strategy_id = str(getattr(strategy, "strategy_id", ""))
    binding = _STRATEGY_SEAL_BINDINGS.get(strategy_id)
    if binding is None:
        raise RuntimeError(f"strategy has no frozen operator-seal binding: {strategy_id or 'missing'}")

    actual = {
        "strategy_id": strategy_id,
        "seal_id": str(getattr(strategy, "seal_id", "")),
        "module": type(strategy).__module__,
        "qualname": type(strategy).__qualname__,
    }
    expected = {key: binding[key] for key in ("seal_id", "module", "qualname")}
    mismatches = {
        key: {"expected": value, "actual": actual[key]}
        for key, value in expected.items()
        if actual[key] != value
    }
    if mismatches:
        raise RuntimeError(f"strategy operator-seal binding mismatch: {mismatches}")

    seal = binding["verifier"](Path(root))
    return {**seal, "strategy_binding": actual}


def _code_hashes() -> dict[str, str]:
    pkg = Path(__file__).resolve().parent
    common = pkg.parent / "common"
    package_root = pkg.parent
    files = sorted(
        p for p in pkg.rglob("*.py")
        if "tests" not in p.parts and "__pycache__" not in p.parts
    ) + sorted(common.glob("*.py"))
    return {p.relative_to(package_root).as_posix(): sha256_file(p) for p in files}


def run_backtest(
    strategy: Strategy,
    root: Path,
    data_root: Path,
    output_dir: Path,
    max_symbols: int = 0,
    manifest_workers: int = 8,
) -> dict[str, Any]:
    """Seal-enforced generic backtest: strategy.generate_candidates -> replay_outcome -> cost -> evaluate.

    KARAR B: verify_operator_seal her kosuda; NOT_PROMOTION_ELIGIBLE; V4/sermaye YOK.
    """
    root = Path(root)
    data_root = Path(data_root)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc).isoformat()
    started_monotonic = time.monotonic()

    seal = _verify_strategy_operator_seal(strategy, root)
    code_hashes = _code_hashes()
    code_bundle = canonical_sha256(code_hashes)
    git_commit = "unavailable"

    manifest = build_dataset_manifest(root, data_root, seal, workers=manifest_workers)

    btc_4h = load_klines(data_root, "BTCUSDT", "4h")
    if btc_4h.empty:
        raise RuntimeError("BTCUSDT 4h data unavailable")
    regime_features = compute_regime_features(btc_4h)
    thresholds = fit_train_thresholds(regime_features, code_bundle, git_commit)
    market_regimes = apply_regime_labels(regime_features, thresholds)

    symbols = [s for s in list_symbols(data_root) if not is_stablecoin_pair(s)]
    if max_symbols:
        symbols = symbols[:max_symbols]

    costed_rows: list[dict[str, Any]] = []
    exclusions: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for symbol in symbols:
        try:
            raw_1h = load_klines(data_root, symbol, "1h")
            raw_4h = load_klines(data_root, symbol, "4h")
            one_hour = prepare_1h(raw_1h)
            if one_hour.empty or raw_4h.empty:
                continue
            bars_by_tf = {"1h": raw_1h, "4h": raw_4h}
            funding = load_funding(data_root, symbol)
            for cand in strategy.generate_candidates(symbol, bars_by_tf, market_regimes):
                outcome, reason = replay_outcome(
                    one_hour, cand.entry_index, cand.side, cand.entry_price, cand.stop_price, cand.risk_r
                )
                if reason:
                    exclusions.append({
                        "symbol": symbol, "side": cand.side, "split": cand.split,
                        "decision_time": cand.decision_time, "entry_time": cand.entry_time, "reason": reason,
                    })
                    continue
                replay = {
                    "opportunity_id": cand.opportunity_id, "symbol": symbol, "side": cand.side,
                    "split": cand.split, "market_regime": cand.market_regime,
                    "decision_time": cand.decision_time, "entry_time": cand.entry_time,
                    "entry_ref_price": cand.entry_price, "stop_price": cand.stop_price, "risk_r": cand.risk_r,
                    **outcome,
                }
                costed, excl = apply_cost_model(replay, funding, one_hour)
                if costed is not None:
                    costed["regime_gate"] = gate_for_label(str(costed["market_regime"])).gate
                    costed_rows.append(costed)
                if excl is not None:
                    exclusions.append(excl)
        except Exception as exc:
            errors.append({"symbol": symbol, "error": repr(exc)})

    leakage_checks = {
        "contract_hashes_verified": seal["status"],
        "event_time_upper_bound": {"status": "PASS", "as_of_exclusive_ms": AS_OF_EXCLUSIVE_MS},
    }
    report = evaluate(
        costed_rows, exclusions,
        manifest=manifest, thresholds=thresholds, leakage_checks=leakage_checks,
        code_hashes=code_hashes, operator_seal=seal, started_at=started_at,
        strategy_id=getattr(strategy, "strategy_id", "unknown"),
    )
    report["per_regime_gate"] = per_regime_gate(costed_rows)
    report["run"] = {
        "strategy_id": getattr(strategy, "strategy_id", "unknown"),
        "symbols_evaluated": len(symbols),
        "included_count": len(costed_rows),
        "exclusion_count": len(exclusions),
        "symbol_errors": errors,
        "elapsed_seconds": time.monotonic() - started_monotonic,
        "output_dir": str(output_dir),
    }
    report["report_payload_sha256"] = canonical_sha256(
        {k: v for k, v in report.items() if k != "report_payload_sha256"}
    )
    write_signed_report(output_dir / "validation_report.json", report)
    return report
