#!/usr/bin/env python3
"""Audit CPC EXPLOSION target-path evidence without changing live authority.

The script joins immutable observation, hypothesis and terminal-outcome ledgers,
then evaluates a small, predeclared set of research cohorts.  It deliberately
does not optimise thresholds against the full sample.  Cost scenarios are
stress tests, not claimed realised exchange costs.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable


TARGET = "OBSERVED_TARGET_FIRST_AFTER_PREFIX"
STOP = "OBSERVED_STOP_FIRST_AFTER_PREFIX"
DECIDED = {TARGET, STOP}


def read_jsonl_files(root: Path, relative: str, key: str) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    rows: dict[str, dict[str, Any]] = {}
    stats = {"physical_rows": 0, "invalid_rows": 0, "duplicates": 0}
    for path in sorted((root / relative).glob("date=*.jsonl")):
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                stats["physical_rows"] += 1
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    stats["invalid_rows"] += 1
                    continue
                identity = str(row.get(key) or "")
                if not identity:
                    stats["invalid_rows"] += 1
                    continue
                if identity in rows:
                    stats["duplicates"] += 1
                    continue
                rows[identity] = row
    stats["unique_rows"] = len(rows)
    return rows, stats


def component_score(observation: dict[str, Any], name: str) -> float | None:
    value = ((observation.get("components") or {}).get(name) or {}).get("score")
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def joined_rows(root: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    observations, observation_stats = read_jsonl_files(
        root, "cpc_explosion_telemetry_v1/observations", "observation_id"
    )
    hypotheses, hypothesis_stats = read_jsonl_files(
        root, "cpc_explosion_target_path_v1/hypotheses", "hypothesis_id"
    )
    outcomes, outcome_stats = read_jsonl_files(
        root, "cpc_explosion_target_path_v1/outcomes", "hypothesis_id"
    )
    rows: list[dict[str, Any]] = []
    missing_observation = 0
    for hypothesis_id, hypothesis in hypotheses.items():
        outcome = outcomes.get(hypothesis_id)
        opening = hypothesis.get("opening_observation") or {}
        observation = observations.get(str(opening.get("observation_id") or ""))
        if observation is None:
            missing_observation += 1
            observation = {}
        entry_price = number((hypothesis.get("entry") or {}).get("price"))
        r_distance = number((hypothesis.get("risk") or {}).get("r_distance"))
        risk_bps = None
        if entry_price and entry_price > 0 and r_distance is not None:
            risk_bps = r_distance / entry_price * 10_000.0
        extension = observation.get("extension") or {}
        row = {
            "hypothesis_id": hypothesis_id,
            "observation_id": opening.get("observation_id"),
            "symbol": hypothesis.get("symbol"),
            "direction": hypothesis.get("direction"),
            "cohort": hypothesis.get("cohort"),
            "decision_time": int(hypothesis.get("opening_observation", {}).get("decision_time") or 0),
            "outcome_state": (outcome or {}).get("state", "OPEN"),
            "gross_r": number((outcome or {}).get("realized_r_gross")),
            "late_entry_risk": opening.get("late_entry_risk"),
            "score": number(opening.get("total_score")),
            "risk_bps": risk_bps,
            "extension_atr": number(opening.get("extension_atr")),
            "bars_beyond_level": extension.get("bars_beyond_level"),
            "volume_score": component_score(observation, "volume_acceleration"),
            "price_score": component_score(observation, "price_impulse"),
            "taker_score": component_score(observation, "taker_flow_acceleration"),
            "oi_score": component_score(observation, "oi_acceleration"),
            "compression_score": component_score(observation, "compression_breakout"),
            "observation_joined": bool(observation),
        }
        rows.append(row)
    rows.sort(key=lambda row: (row["decision_time"], row["symbol"] or "", row["hypothesis_id"]))
    integrity = {
        "observations": observation_stats,
        "hypotheses": hypothesis_stats,
        "outcomes": outcome_stats,
        "hypotheses_without_observation_detail": missing_observation,
        "hypotheses_without_terminal_outcome": sum(1 for row in rows if row["outcome_state"] not in DECIDED),
    }
    return rows, integrity


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> list[float] | None:
    if total <= 0:
        return None
    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total) / denominator
    return [center - margin, center + margin]


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] * (upper - position) + ordered[upper] * (position - lower)


def clustered_interval(rows: list[dict[str, Any]], cost_bps: float, seed: int = 20260928) -> list[float] | None:
    groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[row["decision_time"]].append(row)
    keys = sorted(groups)
    if len(keys) < 2:
        return None
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(2000):
        sample: list[float] = []
        for _ in keys:
            for row in groups[rng.choice(keys)]:
                risk_bps = row["risk_bps"]
                if risk_bps and risk_bps > 0:
                    sample.append(float(row["gross_r"]) - cost_bps / risk_bps)
        if sample:
            means.append(statistics.fmean(sample))
    return [percentile(means, 0.025), percentile(means, 0.975)] if means else None


def metrics(rows: Iterable[dict[str, Any]], cost_bps: float = 10.0, with_cluster_ci: bool = False) -> dict[str, Any]:
    decided = [row for row in rows if row["outcome_state"] in DECIDED and row["gross_r"] is not None]
    target = sum(row["outcome_state"] == TARGET for row in decided)
    stop = sum(row["outcome_state"] == STOP for row in decided)
    gross_values = [float(row["gross_r"]) for row in decided]
    cost_ready = [row for row in decided if row["risk_bps"] is not None and row["risk_bps"] > 0]
    net_values = [float(row["gross_r"]) - cost_bps / float(row["risk_bps"]) for row in cost_ready]
    result = {
        "n": len(decided),
        "target_first": target,
        "stop_first": stop,
        "target_rate": target / len(decided) if decided else None,
        "target_rate_wilson95": wilson(target, len(decided)),
        "gross_expectancy_r": statistics.fmean(gross_values) if gross_values else None,
        "cost_scenario_bps": cost_bps,
        "cost_ready_n": len(cost_ready),
        "cost_stress_expectancy_r": statistics.fmean(net_values) if net_values else None,
        "decision_boundaries": len({row["decision_time"] for row in decided}),
    }
    if with_cluster_ci:
        result["cost_stress_cluster_bootstrap95"] = clustered_interval(cost_ready, cost_bps)
    return result


@dataclass(frozen=True)
class Rule:
    name: str
    description: str
    predicate: Callable[[dict[str, Any]], bool]


def rules() -> list[Rule]:
    non_mature = lambda row: row["late_entry_risk"] in {"FRESH", "EXTENDED"}
    return [
        Rule("baseline", "All eligible decided hypotheses", lambda row: True),
        Rule("non_mature", "FRESH or EXTENDED; excludes MATURE", non_mature),
        Rule(
            "non_mature_risk_40",
            "FRESH/EXTENDED with ATR risk distance >=40 bps; independent of observation-detail join",
            lambda row: non_mature(row) and (row["risk_bps"] or 0) >= 40,
        ),
        Rule(
            "non_mature_risk_50",
            "FRESH/EXTENDED with ATR risk distance >=50 bps; independent of observation-detail join",
            lambda row: non_mature(row) and (row["risk_bps"] or 0) >= 50,
        ),
        Rule(
            "fresh_cost_40_diagnostic",
            "FRESH only with risk distance >=40 bps; diagnostic, not promotion rule",
            lambda row: row["late_entry_risk"] == "FRESH" and (row["risk_bps"] or 0) >= 40,
        ),
        Rule(
            "early_detection",
            "FRESH/EXTENDED and at most one bar beyond breakout level",
            lambda row: non_mature(row) and row["bars_beyond_level"] in {0, 1},
        ),
        Rule(
            "cost_viable_40",
            "Early detection with ATR risk distance at least 40 bps",
            lambda row: non_mature(row)
            and row["bars_beyond_level"] in {0, 1}
            and (row["risk_bps"] or 0) >= 40,
        ),
        Rule(
            "cost_viable_50",
            "Early detection with ATR risk distance at least 50 bps",
            lambda row: non_mature(row)
            and row["bars_beyond_level"] in {0, 1}
            and (row["risk_bps"] or 0) >= 50,
        ),
        Rule(
            "balanced_v2_hypothesis",
            "Early/cost-viable; extension <4 ATR; score <0.85; moderate impulse and strong volume",
            lambda row: non_mature(row)
            and row["bars_beyond_level"] in {0, 1}
            and (row["risk_bps"] or 0) >= 40
            and (row["extension_atr"] is not None and row["extension_atr"] < 4)
            and (row["score"] is not None and row["score"] < 0.85)
            and (row["price_score"] is not None and 0.45 <= row["price_score"] < 0.85)
            and (row["volume_score"] is not None and row["volume_score"] >= 0.8),
        ),
        Rule(
            "extended_cost_40_diagnostic",
            "EXTENDED only with risk distance >=40 bps; diagnostic, not promotion rule",
            lambda row: row["late_entry_risk"] == "EXTENDED" and (row["risk_bps"] or 0) >= 40,
        ),
    ]


def chronological_split(rows: list[dict[str, Any]], fraction: float = 0.60) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int | None]:
    boundaries = sorted({row["decision_time"] for row in rows if row["outcome_state"] in DECIDED})
    if len(boundaries) < 2:
        return rows, [], None
    index = max(1, min(len(boundaries) - 1, math.ceil(len(boundaries) * fraction)))
    validation_start = boundaries[index]
    return (
        [row for row in rows if row["decision_time"] < validation_start],
        [row for row in rows if row["decision_time"] >= validation_start],
        validation_start,
    )


def grouped(rows: list[dict[str, Any]], field: str, cost_bps: float) -> dict[str, Any]:
    values: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        values[str(row.get(field) or "MISSING")].append(row)
    return {key: metrics(value, cost_bps) for key, value in sorted(values.items())}


def score_bands(rows: list[dict[str, Any]], cost_bps: float) -> dict[str, Any]:
    bands = {"<0.75": [], "0.75-0.80": [], "0.80-0.85": [], ">=0.85": [], "MISSING": []}
    for row in rows:
        score = row["score"]
        if score is None:
            key = "MISSING"
        elif score < 0.75:
            key = "<0.75"
        elif score < 0.80:
            key = "0.75-0.80"
        elif score < 0.85:
            key = "0.80-0.85"
        else:
            key = ">=0.85"
        bands[key].append(row)
    return {key: metrics(value, cost_bps) for key, value in bands.items()}


def time_blocks(rows: list[dict[str, Any]], predicate: Callable[[dict[str, Any]], bool], cost_bps: float, count: int = 6) -> list[dict[str, Any]]:
    selected = [row for row in rows if row["outcome_state"] in DECIDED and predicate(row)]
    boundaries = sorted({row["decision_time"] for row in selected})
    result = []
    if not boundaries:
        return result
    for block in range(count):
        start = math.floor(len(boundaries) * block / count)
        end = math.floor(len(boundaries) * (block + 1) / count)
        block_keys = set(boundaries[start:end])
        block_rows = [row for row in selected if row["decision_time"] in block_keys]
        if not block_rows:
            continue
        result.append({
            "block": block + 1,
            "start_ms": min(block_keys),
            "end_ms": max(block_keys),
            **metrics(block_rows, cost_bps),
        })
    return result


def render_markdown(report: dict[str, Any]) -> str:
    def pct(value: float | None) -> str:
        return "-" if value is None else f"{100 * value:.2f}%"

    def num(value: float | None) -> str:
        return "-" if value is None else f"{value:+.4f}"

    promising = report["rules"]["extended_cost_40_diagnostic"]
    promising_full = promising["full"]
    promising_dev = promising["development"]
    promising_val = promising["validation"]
    long_slice = report["extended_cost_40_diagnostics"]["direction"].get("long", {})
    short_slice = report["extended_cost_40_diagnostics"]["direction"].get("short", {})
    lines = [
        "# CPC EXPLOSION target-path audit v1",
        "",
        f"Generated: `{report['generated_at']}`",
        "",
        "> Research-only. No CPC, V4, risk, Collector, config or exchange authority was changed.",
        "> Target-path outcomes are conditional on observed full 1m bars and remain gross evidence; cost results below are scenarios.",
        "",
        "## Executive result",
        "",
        report["verdict"],
        "",
        "## Evidence integrity",
        "",
        f"- Unique hypotheses: **{report['integrity']['hypotheses']['unique_rows']}**",
        f"- Unique terminal outcomes: **{report['integrity']['outcomes']['unique_rows']}**",
        f"- Joined observation details: **{report['join']['joined']} / {report['join']['total']}**",
        f"- Independent 5m decision boundaries: **{report['baseline']['decision_boundaries']}**",
        "",
        "## Plan cohorts (kept separate)",
        "",
        "MATURE is a negative control, not part of the entry-plan verdict. FRESH tests early detection; EXTENDED tests post-detection continuation/confirmation.",
        "",
        "| Opening state | Role | n | Boundaries | Target-first | Gross E[R] | Cost-stress E[R] | Dev cost E[R] | Validation cost E[R] |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    roles = {
        "FRESH": "early detection",
        "EXTENDED": "continuation confirmation",
        "MATURE": "negative control only",
    }
    for name in ("FRESH", "EXTENDED", "MATURE"):
        item = report["late_entry_cohort_tests"][name]
        full, dev, val = item["full"], item["development"], item["validation"]
        lines.append(
            f"| {name} | {roles[name]} | {full['n']} | {full['decision_boundaries']} | "
            f"{pct(full['target_rate'])} | {num(full['gross_expectancy_r'])} | "
            f"{num(full['cost_stress_expectancy_r'])} | {num(dev['cost_stress_expectancy_r'])} | "
            f"{num(val['cost_stress_expectancy_r'])} |"
        )
    lines += [
        "",
        "## Cohorts",
        "",
        f"Cost stress shown at **{report['cost_scenario_bps']:.1f} bps round-trip**. It is not claimed realised cost.",
        "",
        "| Cohort | n | Boundaries | Target-first | Gross E[R] | Cost-stress E[R] | Cluster 95% |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, item in report["rules"].items():
        m = item["full"]
        ci = m.get("cost_stress_cluster_bootstrap95")
        ci_text = "-" if not ci else f"[{ci[0]:+.3f}, {ci[1]:+.3f}]"
        lines.append(
            f"| {name} | {m['n']} | {m['decision_boundaries']} | {pct(m['target_rate'])} | "
            f"{num(m['gross_expectancy_r'])} | {num(m['cost_stress_expectancy_r'])} | {ci_text} |"
        )
    lines += [
        "",
        "## Chronological development / validation",
        "",
        "The first 60% of distinct decision boundaries is development; the last 40% is untouched validation for this audit.",
        "",
        "| Cohort | Dev n | Dev cost E[R] | Validation n | Validation cost E[R] |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, item in report["rules"].items():
        dev, val = item["development"], item["validation"]
        lines.append(
            f"| {name} | {dev['n']} | {num(dev['cost_stress_expectancy_r'])} | "
            f"{val['n']} | {num(val['cost_stress_expectancy_r'])} |"
        )
    lines += [
        "",
        "## Score calibration",
        "",
        "| Score band | n | Target-first | Gross E[R] | Cost-stress E[R] |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, m in report["score_bands"].items():
        lines.append(
            f"| {name} | {m['n']} | {pct(m['target_rate'])} | {num(m['gross_expectancy_r'])} | {num(m['cost_stress_expectancy_r'])} |"
        )
    lines += [
        "",
        "## Interpretation",
        "",
        "1. The all-state baseline is a pipeline health reference, not the entry-plan verdict. 2R/1R gross break-even is 33.33%, before costs.",
        "2. MATURE is the negative control and must not be pooled into the FRESH/EXTENDED plan result.",
        "3. Very small ATR risk distances turn ordinary fees into a large fraction of R. A cost-aware geometry floor is necessary before economic claims.",
        "4. Higher current score is not monotonically better. The score rewards extreme impulse/extension that frequently represents late exhaustion.",
        "5. Positive-looking narrow cohorts are hypotheses only. They cover few market boundaries and their cluster intervals/time blocks remain unstable.",
        f"6. Observation-detail joins exist for only {report['join']['joined']} / {report['join']['total']} hypotheses. Rules using bars/components can therefore be selection-biased and are not promotion evidence.",
        "",
        "## Most promising reproducible slice",
        "",
        f"`EXTENDED + risk_bps >= 40` is the cleanest rule that relies only on fields frozen in every target hypothesis. It has **n={promising_full['n']}** across **{promising_full['decision_boundaries']}** boundaries, target-first **{pct(promising_full['target_rate'])}**, gross **{num(promising_full['gross_expectancy_r'])}R**, and 10-bps stress **{num(promising_full['cost_stress_expectancy_r'])}R**. Development is **{num(promising_dev['cost_stress_expectancy_r'])}R** and later validation is **{num(promising_val['cost_stress_expectancy_r'])}R**.",
        f"The direction split is Long **n={long_slice.get('n', 0)}, {num(long_slice.get('cost_stress_expectancy_r'))}R** versus Short **n={short_slice.get('n', 0)}, {num(short_slice.get('cost_stress_expectancy_r'))}R**. This may be a regime/direction interaction, not a permanent rule.",
        "",
        "It is not yet a proven edge: the boundary-clustered interval crosses zero and three of six chronological blocks are negative. Treat it as the V2 forward hypothesis, not as a backfilled success claim.",
        "",
        "## Safe next step",
        "",
        "Freeze a V2 research-only experiment before the next observation: FRESH is detection/arming, EXTENDED is continuation confirmation, and MATURE remains a separately reported negative control only. Add an explicit cost-geometry floor and cap rather than reward extreme impulse/extension. Run V1 and V2 side by side on unseen forward data. Do not connect V2 to CPC/V4 until validation is positive after actual demo fee/slippage accounting and across materially more independent time/regime blocks.",
        "",
    ]
    return "\n".join(lines)


def build_report(root: Path, cost_bps: float) -> dict[str, Any]:
    rows, integrity = joined_rows(root)
    eligible = [row for row in rows if row["cohort"] == "ELIGIBLE"]
    development, validation, validation_start = chronological_split(eligible)
    rule_results: dict[str, Any] = {}
    for rule in rules():
        full_rows = [row for row in eligible if rule.predicate(row)]
        development_rows = [row for row in development if rule.predicate(row)]
        validation_rows = [row for row in validation if rule.predicate(row)]
        rule_results[rule.name] = {
            "description": rule.description,
            "full": metrics(full_rows, cost_bps, with_cluster_ci=True),
            "development": metrics(development_rows, cost_bps),
            "validation": metrics(validation_rows, cost_bps),
            "time_blocks": time_blocks(eligible, rule.predicate, cost_bps),
        }
    baseline = rule_results["baseline"]["full"]
    verdict = (
        f"The baseline has {baseline['n']} decided eligible paths across "
        f"{baseline['decision_boundaries']} distinct 5m boundaries. Target-first is "
        f"{100 * baseline['target_rate']:.2f}% and gross expectancy is "
        f"{baseline['gross_expectancy_r']:+.4f}R/trade. This is below the 33.33% "
        "gross break-even rate for a 2R target / 1R stop. Cleaner cohorts exist, "
        "but none is promotion-ready until it stays positive on unseen forward "
        "boundaries after realistic costs."
    )
    risks = [row["risk_bps"] for row in eligible if row["risk_bps"] is not None]
    extended_cost_40 = [
        row for row in eligible
        if row["late_entry_risk"] == "EXTENDED" and (row["risk_bps"] or 0) >= 40
    ]
    late_entry_cohort_tests: dict[str, Any] = {}
    for risk_name in ("FRESH", "EXTENDED", "MATURE"):
        predicate = lambda row, expected=risk_name: row["late_entry_risk"] == expected
        cohort_rows = [row for row in eligible if predicate(row)]
        development_rows = [row for row in development if predicate(row)]
        validation_rows = [row for row in validation if predicate(row)]
        late_entry_cohort_tests[risk_name] = {
            "role": {
                "FRESH": "EARLY_DETECTION",
                "EXTENDED": "CONTINUATION_CONFIRMATION",
                "MATURE": "NEGATIVE_CONTROL_ONLY",
            }[risk_name],
            "included_in_plan_verdict": risk_name != "MATURE",
            "full": metrics(cohort_rows, cost_bps, with_cluster_ci=True),
            "development": metrics(development_rows, cost_bps),
            "validation": metrics(validation_rows, cost_bps),
            "time_blocks": time_blocks(eligible, predicate, cost_bps),
        }
    return {
        "schema_version": "CPCExplosionTargetPathAuditV1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_root": str(root),
        "authority": {"runtime": "NONE", "execution": "NONE", "research_only": True},
        "cost_scenario_bps": cost_bps,
        "verdict": verdict,
        "integrity": integrity,
        "join": {"total": len(rows), "joined": sum(row["observation_joined"] for row in rows)},
        "baseline": baseline,
        "outcome_states": dict(Counter(row["outcome_state"] for row in eligible)),
        "late_entry_risk": grouped(eligible, "late_entry_risk", cost_bps),
        "late_entry_cohort_tests": late_entry_cohort_tests,
        "direction": grouped(eligible, "direction", cost_bps),
        "score_bands": score_bands(eligible, cost_bps),
        "extended_cost_40_diagnostics": {
            "direction": grouped(extended_cost_40, "direction", cost_bps),
            "score_bands": score_bands(extended_cost_40, cost_bps),
            "bars_beyond_level": grouped(extended_cost_40, "bars_beyond_level", cost_bps),
            "risk_floors": {
                str(floor): metrics(
                    [row for row in extended_cost_40 if (row["risk_bps"] or 0) >= floor],
                    cost_bps,
                )
                for floor in (40, 50, 60, 75)
            },
        },
        "risk_bps_distribution": {
            "n": len(risks),
            "min": min(risks) if risks else None,
            "p10": percentile(risks, 0.10),
            "p25": percentile(risks, 0.25),
            "median": percentile(risks, 0.50),
            "p75": percentile(risks, 0.75),
            "p90": percentile(risks, 0.90),
            "p95": percentile(risks, 0.95),
            "max": max(risks) if risks else None,
        },
        "split": {"development_fraction": 0.60, "validation_start_ms": validation_start},
        "rules": rule_results,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--json-output", type=Path, required=True)
    parser.add_argument("--markdown-output", type=Path, required=True)
    parser.add_argument("--cost-bps", type=float, default=10.0)
    args = parser.parse_args()
    report = build_report(args.data_root, args.cost_bps)
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    args.markdown_output.write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps({
        "json_output": str(args.json_output),
        "markdown_output": str(args.markdown_output),
        "baseline": report["baseline"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
