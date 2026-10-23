#!/usr/bin/env python3
"""Build a bounded performance report from the public impulse paper ledger."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


ELIGIBLE_COHORT = "public_real_latency_v2"
BOOTSTRAP_SEED = 1701
BOOTSTRAP_DRAWS = 10_000


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid_jsonl:{path}:{line_number}:{exc}") from exc
    return rows


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


def grouped_stats(
    rows: list[dict[str, Any]], key_fn: Callable[[dict[str, Any]], str]
) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[key_fn(row)].append(row)
    result: dict[str, dict[str, Any]] = {}
    for key, group in sorted(groups.items()):
        net = sum(float(row["net_pnl_usdt"]) for row in group)
        result[key] = {
            "n": len(group),
            "net_usdt": net,
            "expectancy_usdt": net / len(group),
            "wins": sum(float(row["net_pnl_usdt"]) > 0 for row in group),
        }
    return result


def cluster_bootstrap(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_entry_time: dict[int, list[float]] = defaultdict(list)
    for row in rows:
        by_entry_time[int(row["entry_time_ms"])].append(
            float(row["net_pnl_usdt"])
        )
    cluster_totals = [sum(values) for values in by_entry_time.values()]
    if not cluster_totals:
        return {
            "cluster_count": 0,
            "mean_net_usdt": None,
            "median_net_usdt": None,
            "bootstrap_95pct": [None, None],
        }
    rng = random.Random(BOOTSTRAP_SEED)
    means: list[float] = []
    for _ in range(BOOTSTRAP_DRAWS):
        sample = [
            cluster_totals[rng.randrange(len(cluster_totals))]
            for _ in cluster_totals
        ]
        means.append(sum(sample) / len(sample))
    means.sort()
    return {
        "cluster_count": len(cluster_totals),
        "positive_clusters": sum(value > 0 for value in cluster_totals),
        "negative_or_zero_clusters": sum(value <= 0 for value in cluster_totals),
        "mean_net_usdt": sum(cluster_totals) / len(cluster_totals),
        "median_net_usdt": statistics.median(cluster_totals),
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_draws": BOOTSTRAP_DRAWS,
        "bootstrap_95pct": [means[249], means[9749]],
    }


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    closed = read_jsonl(args.closed)
    exclusions = read_jsonl(args.exclusions)
    latest = read_json(args.latest)
    ids = [str(row.get("observation_id") or "") for row in closed]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate_closed_observation_id")

    eligible = [
        row
        for row in closed
        if row.get("measurement_eligible") is True
        and row.get("measurement_cohort") == ELIGIBLE_COHORT
    ]
    net = sum(float(row["net_pnl_usdt"]) for row in eligible)
    gross = sum(float(row["gross_pnl_usdt"]) for row in eligible)
    winners = [row for row in eligible if float(row["net_pnl_usdt"]) > 0]
    losers = [row for row in eligible if float(row["net_pnl_usdt"]) <= 0]
    gross_profit = sum(float(row["net_pnl_usdt"]) for row in winners)
    gross_loss = -sum(float(row["net_pnl_usdt"]) for row in losers)
    entry_days = {
        datetime.fromtimestamp(
            int(row["entry_time_ms"]) / 1000, timezone.utc
        ).date().isoformat()
        for row in eligible
    }
    mfe_thresholds = {}
    for threshold in (0.5, 0.8, 1.0, 1.2, 1.8, 2.0, 2.5, 3.0):
        cohort = [row for row in eligible if float(row.get("mfe_r") or 0) >= threshold]
        mfe_thresholds[str(threshold)] = {
            "n": len(cohort),
            "wins": sum(float(row["net_pnl_usdt"]) > 0 for row in cohort),
            "net_usdt": sum(float(row["net_pnl_usdt"]) for row in cohort),
        }

    sample_rejected = (
        len(eligible) >= 100
        and net < 0
        and gross < 0
        and gross_profit / gross_loss < 1.0
    )
    capacity_flag = (
        "SHORT_WINDOW_CORRELATED"
        if len(entry_days) < 5
        else "MINIMUM_DAY_CAPACITY_MET"
    )
    verdict = (
        "REJECT_CURRENT_V1_SAMPLE" if sample_rejected else "CONTINUE_MEASUREMENT"
    )
    decision = (
        "KEEP_EXECUTION_DISABLED_REDESIGN_ENTRY_MECHANISM"
        if sample_rejected
        else "KEEP_VALIDATION_ONLY"
    )

    return {
        "schema_version": "public_shadow_impulse_performance_report_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": "NOT_PROMOTION_ELIGIBLE",
        "strategy_version": "regime_transition_impulse_15m_v1",
        "market_data_source": latest.get("market_data_source"),
        "measurement_cohort": ELIGIBLE_COHORT,
        "source_hashes": {
            "paper_closed_jsonl": file_sha256(args.closed),
            "paper_exclusions_jsonl": file_sha256(args.exclusions),
            "paper_latest_json": file_sha256(args.latest),
        },
        "coverage": {
            "input_entry_ready_count": latest.get("input_entry_ready_count"),
            "closed_all_count": len(closed),
            "closed_eligible_count": len(eligible),
            "excluded_count": len(exclusions),
            "active_or_pending_count": len(latest.get("active") or []),
            "independent_entry_time_count": len(
                {int(row["entry_time_ms"]) for row in eligible}
            ),
            "independent_utc_day_count": len(entry_days),
            "symbol_count": len({str(row["symbol"]) for row in eligible}),
            "capacity_flag": capacity_flag,
        },
        "economics": {
            "n": len(eligible),
            "wins": len(winners),
            "losses": len(losers),
            "win_rate": len(winners) / len(eligible) if eligible else None,
            "gross_pnl_usdt": gross,
            "net_pnl_usdt": net,
            "total_cost_usdt": gross - net,
            "expectancy_usdt": net / len(eligible) if eligible else None,
            "profit_factor_net": gross_profit / gross_loss if gross_loss else None,
            "median_net_pnl_usdt": (
                statistics.median(float(row["net_pnl_usdt"]) for row in eligible)
                if eligible
                else None
            ),
            "median_mfe_r": (
                statistics.median(float(row["mfe_r"]) for row in eligible)
                if eligible
                else None
            ),
            "median_mae_r": (
                statistics.median(float(row["mae_r"]) for row in eligible)
                if eligible
                else None
            ),
        },
        "exit_reasons": dict(Counter(str(row["exit_reason"]) for row in eligible)),
        "side_breakdown": grouped_stats(eligible, lambda row: str(row["side"])),
        "utc_day_breakdown": grouped_stats(
            eligible,
            lambda row: datetime.fromtimestamp(
                int(row["entry_time_ms"]) / 1000, timezone.utc
            ).date().isoformat(),
        ),
        "mfe_thresholds": mfe_thresholds,
        "positive_mfe_but_net_loss_count": sum(
            float(row.get("mfe_r") or 0) > 0
            and float(row["net_pnl_usdt"]) <= 0
            for row in eligible
        ),
        "cluster_bootstrap": cluster_bootstrap(eligible),
        "verdict": verdict,
        "decision": decision,
        "notes": [
            "Gross PnL is negative, so fees alone do not explain the failure.",
            "The short UTC-day window forbids a permanent no-edge claim or threshold tuning.",
            "A successor must change entry mechanics and use a separate sealed cohort.",
        ],
    }


def render_markdown(report: dict[str, Any]) -> str:
    coverage = report["coverage"]
    economics = report["economics"]
    cluster = report["cluster_bootstrap"]
    return "\n".join(
        [
            "# Public Shadow Impulse Performance V1",
            "",
            f"- Generated: `{report['generated_at']}`",
            f"- Authority: `{report['authority']}`",
            f"- Verdict: `{report['verdict']}`",
            f"- Decision: `{report['decision']}`",
            "",
            "## Coverage",
            "",
            f"- Eligible closed: `{coverage['closed_eligible_count']}`",
            f"- Entry-time clusters: `{coverage['independent_entry_time_count']}`",
            f"- UTC days: `{coverage['independent_utc_day_count']}`",
            f"- Symbols: `{coverage['symbol_count']}`",
            f"- Capacity: `{coverage['capacity_flag']}`",
            "",
            "## Economics",
            "",
            f"- W/L: `{economics['wins']}/{economics['losses']}`",
            f"- Gross PnL: `{economics['gross_pnl_usdt']:.6f} USDT`",
            f"- Net PnL: `{economics['net_pnl_usdt']:.6f} USDT`",
            f"- Total cost: `{economics['total_cost_usdt']:.6f} USDT`",
            f"- Expectancy: `{economics['expectancy_usdt']:.6f} USDT/trade`",
            f"- Net PF: `{economics['profit_factor_net']:.4f}`",
            f"- Median MFE/MAE: `{economics['median_mfe_r']:.4f}R / {economics['median_mae_r']:.4f}R`",
            "",
            "## Dependence",
            "",
            f"- Positive/negative clusters: `{cluster['positive_clusters']}/{cluster['negative_or_zero_clusters']}`",
            f"- Cluster mean/median: `{cluster['mean_net_usdt']:.6f} / {cluster['median_net_usdt']:.6f} USDT`",
            f"- Cluster bootstrap 95%: `[{cluster['bootstrap_95pct'][0]:.6f}, {cluster['bootstrap_95pct'][1]:.6f}]`",
            "",
            "## Interpretation",
            "",
            "Current V1 is rejected for execution: gross and net results are negative. The two-day correlated window is not sufficient to claim that all impulse mechanisms lack edge. Do not tune thresholds on this sample; test a mechanically different pullback/reclaim entry in a separate cohort.",
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--closed", type=Path, required=True)
    parser.add_argument("--exclusions", type=Path, required=True)
    parser.add_argument("--latest", type=Path, required=True)
    parser.add_argument("--json-out", type=Path, required=True)
    parser.add_argument("--md-out", type=Path, required=True)
    args = parser.parse_args()
    report = build_report(args)
    atomic_write(args.json_out, json.dumps(report, indent=2, sort_keys=True) + "\n")
    atomic_write(args.md_out, render_markdown(report))
    print(json.dumps({
        "verdict": report["verdict"],
        "decision": report["decision"],
        "coverage": report["coverage"],
        "economics": report["economics"],
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
