from __future__ import annotations

import json
import os
import glob
import subprocess
import time
import shutil
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from flask import Flask, Response, jsonify, render_template, request


APP_VERSION = "trading_ui_layer_v2_hub_active_surfaces"
PROJECT_MEMORY_ANSWER_SCRIPT = "/srv/ai-server/trading/research_lab/scripts/answer_project_memory.py"
PROJECT_MEMORY_MANIFEST_PATH = "/srv/ai-server/trading/data_lake/project_memory/project_memory_manifest.json"
MARKET_SENTIMENT_PATH = "/srv/ai-server/trading/research_lab/reports/market_sentiment_advice.json"
V4_POLICY_TRUTH_PATH = "/srv/ai-server/trading/research_lab/reports/v4_policy_truth_report.json"
RESEARCH_OVERLAY_PATH = "/srv/ai-server/trading/signal_layer/runtime/research_ui_overlay.json"
LLM_RESEARCH_REPORT_PATH = "/srv/ai-server/trading/signal_layer/runtime/llm_research_report_latest.md"
SYSTEM_HEALTH_REPORT_PATH = "/srv/ai-server/trading/ui_layer/runtime/system_health_report.json"
MAINT_LOG_ROTATION_REPORT_PATH = "/srv/ai-server/trading/maintenance/reports/latest_log_rotation.json"
MAINT_JSONL_PARTITION_REPORT_PATH = "/srv/ai-server/trading/maintenance/reports/latest_jsonl_partition_mirror.json"
RUNTIME_SCHEMA_AUDIT_REPORT_PATH = "/srv/ai-server/trading/maintenance/reports/runtime_schema_contract_audit.json"
DATA_ARCH_CHECK_REPORT_PATH = "/srv/ai-server/trading/maintenance/reports/latest_data_architecture_check.json"
DATA_ARCH_CHECK_SCRIPT = "/srv/ai-server/trading/maintenance/scripts/run_data_architecture_checks.sh"
V4_DECISION_FLOW_SCRIPT = "/srv/ai-server/trading/execution_layer_v4/build_decision_flow_snapshot_once.py"
V4_DECISION_FLOW_SNAPSHOT_PATH = "/srv/ai-server/trading/execution_layer_v4/runtime/decision_flow_snapshot.json"
V4_SHADOW_TRANSFER_CONTRACT_PATH = "/srv/ai-server/trading/execution_layer_v4/runtime/shadow_v4_transfer_contract.json"
DB_REPORT_MIGRATION_ARCHITECTURE_PATH = "/srv/ai-server/trading/DB_REPORT_MIGRATION_ARCHITECTURE.md"
DB_REPORT_COVERAGE_AUDIT_PATH = "/srv/ai-server/trading/research_lab/reports/db_report_coverage_audit.json"
SHADOW_CLOSED_DB_READ_MODEL_PATH = "/srv/ai-server/trading/research_lab/reports/shadow_closed_db_read_model.json"
SHADOW_V4_LEGACY_COMPARISON_PATH = "/srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison.json"
SHADOW_V4_DB_COMPARISON_PATH = "/srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison_db.json"
CANONICAL_DUCKDB_REPORT_PATH = "/srv/ai-server/trading/research_lab/reports/canonical_duckdb_build_report.json"
V4_DB_MIGRATION_PARITY_REPORT_PATH = "/srv/ai-server/trading/research_lab/reports/v4_db_migration_parity_report.json"
V4_CLOSED_TRADES_DB_READ_MODEL_PATH = "/srv/ai-server/trading/research_lab/reports/v4_closed_trades_db_read_model.json"
V4_REWARD_OPPORTUNITY_DB_READ_MODEL_PATH = "/srv/ai-server/trading/research_lab/reports/v4_reward_opportunity_db_read_model.json"
V4_REWARD_ROUTER_TELEMETRY_PATH = "/srv/ai-server/trading/research_lab/reports/v4_reward_router_telemetry.json"
V4_REWARD_LLM_COMMENTARY_PATH = "/srv/ai-server/trading/research_lab/reports/v4_reward_llm_commentary.md"
V4_REWARD_LLM_COMMENTARY_META_PATH = "/srv/ai-server/trading/research_lab/reports/v4_reward_llm_commentary.json"
SHADOW_V4_ALLOCATION_REWARD_BRIDGE_PATH = "/srv/ai-server/trading/research_lab/reports/shadow_v4_allocation_reward_bridge.json"
DUCKDB_SMOKE_REPORT_PATH = "/srv/ai-server/trading/research_lab/reports/duckdb_parquet_smoke_report.json"
DUCKDB_SMOKE_SCRIPT = "/srv/ai-server/trading/research_lab/scripts/build_duckdb_parquet_smoke_report.py"
DATA_LAKE_RISK_ROUTER_REPORT_PATH = "/srv/ai-server/trading/research_lab/reports/data_lake_risk_router_impact_report.json"
DATA_LAKE_RISK_ROUTER_SCRIPT = "/srv/ai-server/trading/research_lab/scripts/build_data_lake_risk_router_impact_report.py"
RESEARCH_PYTHON = "/srv/ai-server/trading/research_lab/.venv/bin/python"
PARQUET_SMOKE_ROOT = "/srv/ai-server/trading/data_lake/parquet_smoke"
PARTITION_ROOT = "/srv/ai-server/trading/data_lake/jsonl_partitions"


PIPELINES: dict[str, dict[str, Any]] = {
    "signal-layer-cycle": {
        "label": "Signal Layer Cycle",
        "scope": "system",
        "unit": "signal-layer-cycle.service",
        "timer": "signal-layer-cycle.timer",
        "log_unit": "signal-layer-cycle.service",
        "kind": "short",
    },
    "ws-collector-watchdog": {
        "label": "Collector Watchdog",
        "scope": "system",
        "unit": "ws-collector-watchdog.service",
        "timer": "ws-collector-watchdog.timer",
        "log_unit": "ws-collector-watchdog.service",
        "kind": "short",
    },
    "research-cycle": {
        "label": "Research Cycle",
        "scope": "system",
        "unit": "trading-research-cycle.service",
        "timer": "trading-research-cycle.timer",
        "log_glob": "/srv/ai-server/trading/research_lab/logs/research_cycle_*.log",
        "kind": "medium",
    },
    "llm-research-report": {
        "label": "LLM Research Report",
        "scope": "system",
        "unit": "trading-research-cycle.service",
        "timer": "trading-research-cycle.timer",
        "log_glob": "/srv/ai-server/trading/research_lab/logs/research_cycle_*.log",
        "artifact": "/srv/ai-server/trading/research_lab/reports/llm_research_report_latest.md",
        "kind": "medium",
        "note": "research cycle icindeki LLM rapor adimi",
    },
    "research-daily-pipeline": {
        "label": "Research Daily Pipeline",
        "scope": "system",
        "unit": "trading-research-daily-pipeline.service",
        "timer": "trading-research-daily-pipeline.timer",
        "log_glob": "/srv/ai-server/trading/research_lab/logs/research_daily_pipeline_*.log",
        "kind": "long",
    },
    "execution-v4-manage": {
        "label": "Execution V4 Manage",
        "scope": "user",
        "unit": "execution-layer-v4-manage.service",
        "timer": "execution-layer-v4-manage.timer",
        "log_unit": "execution-layer-v4-manage.service",
        "kind": "short",
    },
    "execution-v4-strategy-ready": {
        "label": "Strategy -> V4 Ready Chain",
        "scope": "user",
        "unit": "execution-layer-v4-strategy-ready.service",
        "timer": "execution-layer-v4-strategy-ready.path",
        "log_glob": "/srv/ai-server/trading/execution_layer_v4/logs/signal_ready_chain.log",
        "kind": "short",
        "note": "strategy_v4_ready_at degisince V4 decision/submit/protect zincirini calistirir",
    },
    "system-health-audit": {
        "label": "System Health Audit",
        "scope": "user",
        "unit": "trading-system-health-audit.service",
        "timer": "trading-system-health-audit.timer",
        "log_unit": "trading-system-health-audit.service",
        "artifact": SYSTEM_HEALTH_REPORT_PATH,
        "kind": "short",
        "note": "servis, timer, endpoint ve kritik runtime dosyalarini kontrol eder",
    },
    "maintenance-logrotate": {
        "label": "Maintenance Log Rotate",
        "scope": "user",
        "unit": "trading-maintenance-logrotate.service",
        "timer": "trading-maintenance-logrotate.timer",
        "log_unit": "trading-maintenance-logrotate.service",
        "artifact": MAINT_LOG_ROTATION_REPORT_PATH,
        "kind": "short",
        "note": "buyuyen loglari arsivleyip aktif log dosyalarini kucuk tutar",
    },
    "jsonl-partition-mirror": {
        "label": "JSONL Partition Mirror",
        "scope": "user",
        "unit": "trading-jsonl-partition-mirror.service",
        "timer": "trading-jsonl-partition-mirror.timer",
        "log_unit": "trading-jsonl-partition-mirror.service",
        "artifact": MAINT_JSONL_PARTITION_REPORT_PATH,
        "kind": "medium",
        "note": "buyuk JSONL kaynaklarini degistirmeden gunluk partition mirror uretir",
    },
    "duckdb-parquet-smoke": {
        "label": "DuckDB / Parquet Smoke",
        "scope": "user",
        "unit": "trading-duckdb-parquet-smoke.service",
        "timer": "trading-duckdb-parquet-smoke.timer",
        "log_unit": "trading-duckdb-parquet-smoke.service",
        "artifact": DUCKDB_SMOKE_REPORT_PATH,
        "kind": "short",
        "note": "partition mirror uzerinden read-only DuckDB raporu ve Parquet sample uretir",
    },
    "data-architecture-check": {
        "label": "Data Architecture Check",
        "scope": "user",
        "unit": "trading-data-architecture-check.service",
        "timer": "trading-data-architecture-check.timer",
        "log_unit": "trading-data-architecture-check.service",
        "artifact": DATA_ARCH_CHECK_REPORT_PATH,
        "kind": "medium",
        "note": "partition, schema contract, canonical DuckDB, smoke ve risk-router rapor zinciri",
    },
}


CRITICAL_SERVICES: dict[str, dict[str, Any]] = {
    "hub-ui": {
        "label": "Trading Hub UI",
        "group": "UI",
        "scope": "user",
        "unit": "trading-ui-layer.service",
        "note": "Ana kontrol merkezi",
    },
    "execution-v4-ui": {
        "label": "Execution V4 UI",
        "group": "Execution V4",
        "scope": "user",
        "unit": "execution-layer-v4-ui.service",
        "endpoint": "http://127.0.0.1:8094/",
        "note": "Pozisyon, emir, PnL ve admin ekranı",
    },
    "execution-v4-manage": {
        "label": "Execution V4 Manage",
        "group": "Execution V4",
        "scope": "user",
        "unit": "execution-layer-v4-manage.service",
        "timer": "execution-layer-v4-manage.timer",
        "note": "Açık pozisyon yönetimi, protection ve profit/stop lock döngüsü",
    },
    "execution-v4-sync": {
        "label": "Execution V4 Sync",
        "group": "Execution V4",
        "scope": "user",
        "unit": "execution-layer-v4-sync.service",
        "timer": "execution-layer-v4-sync.timer",
        "note": "Fill ve kapanış reconcile döngüsü",
    },
    "execution-v4-strategy-ready": {
        "label": "Strategy -> V4 Ready",
        "group": "Execution V4",
        "scope": "user",
        "unit": "execution-layer-v4-strategy-ready.service",
        "timer": "execution-layer-v4-strategy-ready.path",
        "note": "Strategy ready marker değişince V4 giriş zinciri",
    },
    "collector": {
        "label": "WS Collector",
        "group": "Market Data",
        "scope": "system",
        "unit": "crypto-ws-collector.service",
        "endpoint": "http://127.0.0.1:8000/ws-collector/health",
        "note": "Binance market verisi ve collector API",
    },
    "collector-watchdog": {
        "label": "Collector Watchdog",
        "group": "Market Data",
        "scope": "system",
        "unit": "ws-collector-watchdog.service",
        "timer": "ws-collector-watchdog.timer",
        "note": "Collector canlılık denetimi",
    },
    "signal-cycle": {
        "label": "Signal Layer Cycle",
        "group": "Signal Layer",
        "scope": "system",
        "unit": "signal-layer-cycle.service",
        "timer": "signal-layer-cycle.timer",
        "note": "5 dakikalık ana sinyal üretim döngüsü",
    },
    "shadow-dashboard": {
        "label": "Shadow Dashboard",
        "group": "Shadow",
        "scope": "system",
        "unit": "signal-shadow-dashboard.service",
        "endpoint": "http://127.0.0.1:8721/",
        "note": "Shadow ve research ekranları",
    },
    "shadow-tracker": {
        "label": "Shadow Tracker",
        "group": "Shadow",
        "scope": "system",
        "unit": "signal-shadow-tracker.service",
        "note": "Shadow pozisyon takibi",
    },
    "shadow-v4-trace": {
        "label": "Shadow V4 Trace",
        "group": "Shadow",
        "scope": "user",
        "unit": "shadow-v4-trace.service",
        "timer": "shadow-v4-trace.timer",
        "note": "Shadow planları ile V4 kararlarını karşılaştırır",
    },
    "research-cycle": {
        "label": "Research Cycle",
        "group": "Research",
        "scope": "system",
        "unit": "trading-research-cycle.service",
        "timer": "trading-research-cycle.timer",
        "note": "8 saatlik research/LLM rapor döngüsü",
    },
    "research-daily": {
        "label": "Research Daily Pipeline",
        "group": "Research",
        "scope": "system",
        "unit": "trading-research-daily-pipeline.service",
        "timer": "trading-research-daily-pipeline.timer",
        "note": "Günlük data/research pipeline",
    },
    "v4-research-light": {
        "label": "V4 Research Light",
        "group": "Research",
        "scope": "user",
        "unit": "v4-research-room-light.service",
        "timer": "v4-research-room-light.timer",
        "note": "V4 gerçek kapanışlardan hafif policy/fingerprint raporu",
    },
    "v4-research-data": {
        "label": "V4 Research Data",
        "group": "Research",
        "scope": "user",
        "unit": "v4-research-room-data.service",
        "timer": "v4-research-room-data.timer",
        "note": "V4 kapanışları için research data hazırlığı",
    },
    "system-health-audit": {
        "label": "System Health Audit",
        "group": "Maintenance",
        "scope": "user",
        "unit": "trading-system-health-audit.service",
        "timer": "trading-system-health-audit.timer",
        "note": "Hub sağlık raporu üretimi",
    },
    "maintenance-logrotate": {
        "label": "Log Rotate",
        "group": "Maintenance",
        "scope": "user",
        "unit": "trading-maintenance-logrotate.service",
        "timer": "trading-maintenance-logrotate.timer",
        "note": "Büyüyen logları döndürür",
    },
    "jsonl-partition": {
        "label": "JSONL Partition Mirror",
        "group": "Maintenance",
        "scope": "user",
        "unit": "trading-jsonl-partition-mirror.service",
        "timer": "trading-jsonl-partition-mirror.timer",
        "note": "JSONL partition mirror üretimi",
    },
    "duckdb-smoke": {
        "label": "DuckDB / Parquet Smoke",
        "group": "Maintenance",
        "scope": "user",
        "unit": "trading-duckdb-parquet-smoke.service",
        "timer": "trading-duckdb-parquet-smoke.timer",
        "note": "Read-only DuckDB/Parquet test raporu",
    },
    "data-architecture-check": {
        "label": "Data Architecture Check",
        "group": "Maintenance",
        "scope": "user",
        "unit": "trading-data-architecture-check.service",
        "timer": "trading-data-architecture-check.timer",
        "note": "Data partition, schema ve DuckDB rapor zincirini tek kontrol olarak dogrular",
    },
}


@dataclass(frozen=True)
class Upstream:
    name: str
    base_url: str
    timeout: float = 4.0


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default).rstrip("/")


def _public_url(port: int, path: str = "") -> str:
    host = request.host.split(":", 1)[0]
    scheme = request.headers.get("X-Forwarded-Proto", request.scheme)
    suffix = path if path.startswith("/") or not path else f"/{path}"
    return f"{scheme}://{host}:{port}{suffix}"


def _public_links() -> dict[str, str]:
    return {
        "hub": _public_url(8740),
        "v4_ui": _public_url(8094),
        "v4_decision_lab": _public_url(8094, "/decision-lab"),
        "v4_admin": _public_url(8094, "/admin"),
        "shadow_ui": _public_url(8721),
        "research_ui": _public_url(8721, "/dashboard/research_intelligence.html"),
        "collector_ui": _public_url(8740, "/collector"),
        "collector_api": _public_url(8000),
        "data_lake_ui": _public_url(8740, "/data-lake"),
        "db_report_lab": _public_url(8740, "/db-report-lab"),
        "project_memory": _public_url(8740, "/project-memory"),
    }


UPSTREAMS = {
    "collector": Upstream("collector", _env("COLLECTOR_API_URL", "http://127.0.0.1:8000")),
    "execution": Upstream("execution", _env("EXECUTION_V4_UI_URL", "http://127.0.0.1:8094")),
    "shadow": Upstream("shadow", _env("SHADOW_DASHBOARD_URL", "http://127.0.0.1:8721")),
}


def create_app() -> Flask:
    app = Flask(__name__)

    @app.context_processor
    def inject_links() -> dict[str, Any]:
        return {"links": _public_links()}

    @app.get("/")
    def index() -> str:
        return render_template("index.html", version=APP_VERSION)

    @app.get("/collector")
    def collector() -> str:
        return render_template("collector.html", version=APP_VERSION)

    @app.get("/execution")
    def execution() -> str:
        return render_template("execution.html", version=APP_VERSION)

    @app.get("/data-lake")
    def data_lake() -> str:
        return render_template("data_lake.html", version=APP_VERSION)

    @app.get("/db-report-lab")
    def db_report_lab() -> str:
        return render_template("db_report_lab.html", version=APP_VERSION)

    @app.get("/project-memory")
    def project_memory() -> str:
        return render_template("project_memory.html", version=APP_VERSION)

    @app.get("/api/project-memory/status")
    def project_memory_status() -> Response:
        payload = _read_json_file(PROJECT_MEMORY_MANIFEST_PATH)
        payload["ok"] = bool(payload.get("ok"))
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/project-memory/ask")
    def project_memory_ask() -> Response:
        body = request.get_json(silent=True) or {}
        question = str(body.get("question") or "").strip()
        if not question:
            return jsonify({"ok": False, "error": "question_required"}), 400
        if len(question) > 2000:
            return jsonify({"ok": False, "error": "question_too_long"}), 400
        try:
            proc = subprocess.run(
                [RESEARCH_PYTHON, PROJECT_MEMORY_ANSWER_SCRIPT],
                input=question,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=360,
            )
            payload = json.loads(proc.stdout.strip() or "{}")
        except subprocess.TimeoutExpired:
            return jsonify({"ok": False, "error": "project_memory_timeout"}), 504
        except Exception as exc:
            return jsonify({"ok": False, "error": "project_memory_failed", "message": str(exc)}), 500
        status = 200 if proc.returncode == 0 and payload.get("ok") else 502
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response, status

    @app.get("/api/health")
    def health() -> Response:
        return jsonify(
            {
                "ok": True,
                "version": APP_VERSION,
                "updated_at": time.time(),
                "upstreams": {name: item.base_url for name, item in UPSTREAMS.items()},
            }
        )

    @app.get("/api/system-health")
    def system_health() -> Response:
        try:
            with open(SYSTEM_HEALTH_REPORT_PATH, "r", encoding="utf-8-sig") as handle:
                payload = json.load(handle)
        except Exception as exc:
            return jsonify({"ok": False, "overall": "bad", "error": "system_health_report_unavailable", "message": str(exc), "path": SYSTEM_HEALTH_REPORT_PATH}), 404
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/demo-health")
    def demo_health() -> Response:
        payload = _read_json_file("/srv/ai-server/trading/ui_layer/runtime/demo_health_snapshot.json")
        if not payload:
            payload = {"level": "unknown", "reasons": ["snapshot yok - izleyici henuz calismadi"], "metrics": {}}
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/diagnostics/decision-flow")
    def decision_flow() -> Response:
        refresh = request.args.get("refresh", "1") != "0"
        refresh_error: dict[str, Any] | None = None
        if refresh and os.path.exists(V4_DECISION_FLOW_SCRIPT):
            try:
                proc = subprocess.run(
                    ["python3", V4_DECISION_FLOW_SCRIPT],
                    cwd=os.path.dirname(V4_DECISION_FLOW_SCRIPT),
                    text=True,
                    capture_output=True,
                    timeout=8,
                )
                if proc.returncode != 0:
                    refresh_error = {
                        "error": "snapshot_refresh_failed",
                        "returncode": proc.returncode,
                        "stderr": proc.stderr[-1200:],
                    }
            except subprocess.TimeoutExpired:
                refresh_error = {"error": "snapshot_refresh_timeout", "timeout_seconds": 8}
            except Exception as exc:
                refresh_error = {"error": "snapshot_refresh_exception", "message": str(exc)}
        payload = _read_json_file(V4_DECISION_FLOW_SNAPSHOT_PATH)
        if not payload:
            payload = {
                "schema_version": "v4_decision_flow_snapshot_v1",
                "updated_at": None,
                "status": "critical",
                "summary": {},
                "top_blockers": [],
                "recent_candidates": [],
                "recent_blockers": [],
                "files": [],
                "error": "decision_flow_snapshot_unavailable",
                "path": V4_DECISION_FLOW_SNAPSHOT_PATH,
            }
        payload["refresh_error"] = refresh_error
        payload["shadow_v4_transfer_contract"] = _read_json_file(V4_SHADOW_TRANSFER_CONTRACT_PATH)
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/maintenance")
    def maintenance() -> Response:
        schema_contract = _normalize_schema_contract(_read_json_file(RUNTIME_SCHEMA_AUDIT_REPORT_PATH))
        data_architecture_check = _read_json_file(DATA_ARCH_CHECK_REPORT_PATH)
        payload = {
            "ok": True,
            "updated_at": time.time(),
            "log_rotation": _read_json_file(MAINT_LOG_ROTATION_REPORT_PATH),
            "jsonl_partition": _read_json_file(MAINT_JSONL_PARTITION_REPORT_PATH),
            "schema_contract": schema_contract,
            "canonical_duckdb": _read_json_file(CANONICAL_DUCKDB_REPORT_PATH),
            "v4_db_migration_parity": _read_json_file(V4_DB_MIGRATION_PARITY_REPORT_PATH),
            "v4_closed_trades_db_read_model": _read_json_file(V4_CLOSED_TRADES_DB_READ_MODEL_PATH),
            "duckdb_smoke": _read_json_file(DUCKDB_SMOKE_REPORT_PATH),
            "data_architecture_check": data_architecture_check,
            "paths": {
                "log_rotation_report": MAINT_LOG_ROTATION_REPORT_PATH,
                "jsonl_partition_report": MAINT_JSONL_PARTITION_REPORT_PATH,
                "schema_contract_report": RUNTIME_SCHEMA_AUDIT_REPORT_PATH,
                "canonical_duckdb_report": CANONICAL_DUCKDB_REPORT_PATH,
                "v4_db_migration_parity_report": V4_DB_MIGRATION_PARITY_REPORT_PATH,
                "v4_closed_trades_db_read_model": V4_CLOSED_TRADES_DB_READ_MODEL_PATH,
                "duckdb_smoke_report": DUCKDB_SMOKE_REPORT_PATH,
                "data_architecture_check_report": DATA_ARCH_CHECK_REPORT_PATH,
                "data_architecture_check_script": DATA_ARCH_CHECK_SCRIPT,
                "log_archive": "/srv/ai-server/trading/maintenance/log_archive",
                "partition_root": "/srv/ai-server/trading/data_lake/jsonl_partitions",
            },
            "disk": _disk_usage("/srv/ai-server/trading"),
        }
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/data-lake")
    def data_lake_api() -> Response:
        risk_router = _normalize_risk_router(_read_json_file(DATA_LAKE_RISK_ROUTER_REPORT_PATH))
        payload = {
            "ok": True,
            "updated_at": time.time(),
            "partition": _read_json_file(MAINT_JSONL_PARTITION_REPORT_PATH),
            "schema_contract": _normalize_schema_contract(_read_json_file(RUNTIME_SCHEMA_AUDIT_REPORT_PATH)),
            "canonical_duckdb": _read_json_file(CANONICAL_DUCKDB_REPORT_PATH),
            "v4_db_migration_parity": _read_json_file(V4_DB_MIGRATION_PARITY_REPORT_PATH),
            "v4_closed_trades_db_read_model": _read_json_file(V4_CLOSED_TRADES_DB_READ_MODEL_PATH),
            "data_architecture_check": _read_json_file(DATA_ARCH_CHECK_REPORT_PATH),
            "duckdb_smoke": _read_json_file(DUCKDB_SMOKE_REPORT_PATH),
            "risk_router": risk_router,
            "partition_inventory": _partition_inventory(PARTITION_ROOT),
            "parquet_inventory": _file_inventory(PARQUET_SMOKE_ROOT),
            "paths": {
                "partition_root": PARTITION_ROOT,
                "parquet_smoke_root": PARQUET_SMOKE_ROOT,
                "duckdb_smoke_report": DUCKDB_SMOKE_REPORT_PATH,
                "duckdb_smoke_script": DUCKDB_SMOKE_SCRIPT,
                "canonical_duckdb_report": CANONICAL_DUCKDB_REPORT_PATH,
                "v4_db_migration_parity_report": V4_DB_MIGRATION_PARITY_REPORT_PATH,
                "v4_closed_trades_db_read_model": V4_CLOSED_TRADES_DB_READ_MODEL_PATH,
                "schema_contract_report": RUNTIME_SCHEMA_AUDIT_REPORT_PATH,
                "data_architecture_check_report": DATA_ARCH_CHECK_REPORT_PATH,
                "data_architecture_check_script": DATA_ARCH_CHECK_SCRIPT,
                "risk_router_report": DATA_LAKE_RISK_ROUTER_REPORT_PATH,
                "risk_router_script": DATA_LAKE_RISK_ROUTER_SCRIPT,
            },
        }
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/db-report-lab")
    def db_report_lab_api() -> Response:
        payload = _db_report_lab_payload()
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/data-lake/smoke/start")
    def data_lake_smoke_start() -> Response:
        cmd = [RESEARCH_PYTHON, DUCKDB_SMOKE_SCRIPT]
        res = _run(cmd, timeout=90)
        return jsonify({"ok": res["returncode"] == 0, "command": cmd, **res})

    @app.post("/api/data-lake/risk-router/start")
    def data_lake_risk_router_start() -> Response:
        cmd = [RESEARCH_PYTHON, DATA_LAKE_RISK_ROUTER_SCRIPT]
        res = _run(cmd, timeout=90)
        return jsonify({"ok": res["returncode"] == 0, "command": cmd, **res})

    @app.post("/api/data-lake/checks/start")
    def data_lake_checks_start() -> Response:
        cmd = [DATA_ARCH_CHECK_SCRIPT]
        res = _run(cmd, timeout=600)
        return jsonify({"ok": res["returncode"] == 0, "command": cmd, **res})



    @app.get("/api/research/market-report")
    def market_report() -> Response:
        try:
            with open(RESEARCH_OVERLAY_PATH, "r", encoding="utf-8-sig") as handle:
                overlay = json.load(handle)
        except Exception as exc:
            return jsonify({"ok": False, "error": "research_overlay_unavailable", "message": str(exc), "path": RESEARCH_OVERLAY_PATH}), 404
        report_text = ""
        try:
            with open(LLM_RESEARCH_REPORT_PATH, "r", encoding="utf-8-sig") as handle:
                report_text = handle.read()
        except Exception:
            report_text = ""
        lines = []
        capture = False
        for raw in report_text.splitlines():
            line = raw.strip()
            if line == "## Human Commentary":
                capture = True
                continue
            if capture and line.startswith("## "):
                break
            if capture and line:
                lines.append(line.lstrip("- "))
        commentary = " ".join(lines).strip() or overlay.get("human_market_commentary") or overlay.get("operator_note") or ""
        payload = {
            "ok": True,
            "updated_at": overlay.get("created_at"),
            "mode": overlay.get("mode"),
            "writes_to_live_system": overlay.get("writes_to_live_system"),
            "market_bias": overlay.get("market_bias"),
            "trading_mode": overlay.get("trading_mode"),
            "primary_risk": overlay.get("primary_risk"),
            "breadth_state": overlay.get("breadth_state"),
            "bear_pressure_pct": overlay.get("bear_pressure_pct"),
            "weak_vs_btc_pct": overlay.get("weak_vs_btc_pct"),
            "rs_neg2_pct": overlay.get("rs_neg2_pct"),
            "instability_state": overlay.get("instability_state"),
            "instability_score": overlay.get("instability_score"),
            "instability_trend": overlay.get("instability_trend"),
            "edge_health_trend": overlay.get("edge_health_trend"),
            "breadth_trend": overlay.get("breadth_trend"),
            "edge_warning_total": overlay.get("edge_warning_total"),
            "critical_edge_warnings": overlay.get("critical_edge_warnings"),
            "regime_drift_state": overlay.get("regime_drift_state"),
            "regime_drift_score": overlay.get("regime_drift_score"),
            "edge_decay_state": overlay.get("edge_decay_state"),
            "edge_decay_score": overlay.get("edge_decay_score"),
            "model_staleness_state": overlay.get("model_staleness_state"),
            "model_staleness_score": overlay.get("model_staleness_score"),
            "retrain_priority": overlay.get("retrain_priority"),
            "adaptive_confidence_state": overlay.get("adaptive_confidence_state"),
            "operator_note": overlay.get("operator_note"),
            "commentary": commentary,
        }
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/research/v4-truth-summary")
    def v4_truth_summary() -> Response:
        try:
            with open(V4_POLICY_TRUTH_PATH, "r", encoding="utf-8-sig") as handle:
                report = json.load(handle)
        except Exception as exc:
            return jsonify({"ok": False, "error": "v4_policy_truth_unavailable", "message": str(exc), "path": V4_POLICY_TRUTH_PATH}), 404

        def slim(row: Any) -> dict[str, Any]:
            if not isinstance(row, dict):
                return {}
            return {
                "label": row.get("label") or row.get("key"),
                "closed": row.get("closed"),
                "maturity": row.get("maturity"),
                "winrate_pct": row.get("winrate_pct"),
                "net_pnl_usdt": row.get("net_pnl_usdt"),
                "realized_r": row.get("realized_r"),
                "avg_slippage_pct": row.get("avg_slippage_pct"),
                "avg_latency_seconds": row.get("avg_latency_seconds"),
                "score": row.get("score"),
            }

        payload = {
            "ok": True,
            "updated_at": report.get("updated_at"),
            "closed_count": report.get("closed_count"),
            "mode": report.get("mode"),
            "top_positive_policy": slim(report.get("top_positive_policy_v4")),
            "top_negative_policy": slim(report.get("top_negative_policy_v4")),
            "top_positive_fingerprint": slim(report.get("top_positive_fingerprint_v4")),
            "top_negative_fingerprint": slim(report.get("top_negative_fingerprint_v4")),
        }
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/research/market-sentiment")
    def market_sentiment() -> Response:
        try:
            with open(MARKET_SENTIMENT_PATH, "r", encoding="utf-8-sig") as handle:
                payload = json.load(handle)
        except Exception as exc:
            return jsonify({"ok": False, "error": "market_sentiment_unavailable", "message": str(exc), "path": MARKET_SENTIMENT_PATH}), 404
        payload["ok"] = True
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/pipelines")
    def pipelines() -> Response:
        return jsonify({"ok": True, "updated_at": time.time(), "pipelines": [_pipeline_status(k, v) for k, v in PIPELINES.items()]})

    @app.get("/api/critical-services")
    def critical_services() -> Response:
        rows = [_critical_service_status(k, v) for k, v in CRITICAL_SERVICES.items()]
        bad = [row for row in rows if row["health"] == "bad"]
        warn = [row for row in rows if row["health"] == "warn"]
        payload = {
            "ok": not bad,
            "updated_at": time.time(),
            "summary": {
                "total": len(rows),
                "ok": len([row for row in rows if row["health"] == "ok"]),
                "warn": len(warn),
                "bad": len(bad),
            },
            "services": rows,
        }
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/critical-services/<service_id>/log")
    def critical_service_log(service_id: str) -> Response:
        item = CRITICAL_SERVICES.get(service_id)
        if not item:
            return jsonify({"ok": False, "error": "unknown_service", "service": service_id}), 404
        unit = item.get("unit")
        if not unit:
            return jsonify({"ok": False, "error": "service_has_no_unit", "service": service_id}), 400
        lines = max(20, min(int(request.args.get("lines", "160")), 800))
        user_scope = item.get("scope") == "user"
        payload = {
            "ok": True,
            "service": service_id,
            "label": item.get("label"),
            "source": f"journalctl:{'--user:' if user_scope else ''}{unit}",
            "text": _journal_tail(unit, lines, user_scope),
        }
        response = jsonify(payload)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.post("/api/pipelines/<pipeline_id>/start")
    def pipeline_start(pipeline_id: str) -> Response:
        item = PIPELINES.get(pipeline_id)
        if not item:
            return jsonify({"ok": False, "error": "unknown_pipeline", "pipeline": pipeline_id}), 404
        if item.get("scope") == "log_only":
            return jsonify({"ok": False, "error": "log_only_pipeline", "pipeline": pipeline_id}), 400
        cmd = _systemctl_cmd(item, "start", item["unit"])
        res = _run(cmd, timeout=12)
        return jsonify({"ok": res["returncode"] == 0, "pipeline": pipeline_id, "command": cmd, **res})

    @app.get("/api/pipelines/<pipeline_id>/log")
    def pipeline_log(pipeline_id: str) -> Response:
        item = PIPELINES.get(pipeline_id)
        if not item:
            return jsonify({"ok": False, "error": "unknown_pipeline", "pipeline": pipeline_id}), 404
        lines = max(20, min(int(request.args.get("lines", "160")), 800))
        return jsonify({"ok": True, "pipeline": pipeline_id, **_read_pipeline_log(item, lines)})

    @app.get("/api/proxy/<upstream>/<path:path>")
    def proxy(upstream: str, path: str) -> Response:
        target = UPSTREAMS.get(upstream)
        if not target:
            return jsonify({"ok": False, "error": "unknown_upstream", "upstream": upstream}), 404
        return _proxy_json(target, path, request.query_string.decode("utf-8"))

    return app


def _file_meta(path: str) -> dict[str, Any]:
    try:
        stat = os.stat(path)
        return {
            "path": path,
            "exists": True,
            "size_bytes": stat.st_size,
            "mtime": stat.st_mtime,
            "age_seconds": round(time.time() - stat.st_mtime, 2),
        }
    except Exception as exc:
        return {"path": path, "exists": False, "error": str(exc)}


def _nested(data: Any, *keys: str, default: Any = None) -> Any:
    cur = data
    for key in keys:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(key)
    return default if cur is None else cur


def _count_delta(a: Any, b: Any) -> int | None:
    try:
        return int(a) - int(b)
    except Exception:
        return None


def _relation_delta(legacy: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    legacy_counts = legacy.get("counts") if isinstance(legacy.get("counts"), dict) else {}
    candidate_counts = candidate.get("counts") if isinstance(candidate.get("counts"), dict) else {}
    keys = sorted(set(legacy_counts) | set(candidate_counts))
    return {
        key: {
            "legacy": legacy_counts.get(key, 0),
            "db": candidate_counts.get(key, 0),
            "delta": (candidate_counts.get(key, 0) or 0) - (legacy_counts.get(key, 0) or 0),
        }
        for key in keys
    }


def _report_card(
    report_id: str,
    title: str,
    family: str,
    db_path: str,
    legacy_path: str | None = None,
    promotion: str = "experimental",
    notes: list[str] | None = None,
) -> dict[str, Any]:
    db = _read_json_file(db_path)
    legacy = _read_json_file(legacy_path) if legacy_path else {}
    db_meta = _file_meta(db_path)
    legacy_meta = _file_meta(legacy_path) if legacy_path else {}
    return {
        "id": report_id,
        "title": title,
        "family": family,
        "promotion": promotion,
        "db_ok": bool(db.get("ok", db_meta.get("exists"))),
        "legacy_ok": bool(legacy.get("ok", legacy_meta.get("exists"))) if legacy_path else None,
        "db_meta": db_meta,
        "legacy_meta": legacy_meta,
        "db_summary": _report_summary(db),
        "legacy_summary": _report_summary(legacy) if legacy_path else {},
        "notes": notes or [],
    }


def _report_summary(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    parity = data.get("parity") if isinstance(data.get("parity"), dict) else {}
    return {
        "ok": data.get("ok"),
        "status": data.get("status"),
        "updated_at": data.get("updated_at"),
        "schema_version": data.get("schema_version") or data.get("version"),
        "rows_total": data.get("rows_total") or summary.get("rows_total") or summary.get("closed_count"),
        "closed_count": data.get("closed_count") or summary.get("closed_count") or parity.get("db_closed_count"),
        "winrate_pct": data.get("winrate_pct") or summary.get("winrate_pct") or parity.get("winrate_pct"),
        "counts": data.get("counts") if isinstance(data.get("counts"), dict) else None,
    }


def _db_report_lab_payload() -> dict[str, Any]:
    canonical = _read_json_file(CANONICAL_DUCKDB_REPORT_PATH)
    coverage = _read_json_file(DB_REPORT_COVERAGE_AUDIT_PATH)
    v4_parity = _read_json_file(V4_DB_MIGRATION_PARITY_REPORT_PATH)
    v4_db = _read_json_file(V4_CLOSED_TRADES_DB_READ_MODEL_PATH)
    reward_db = _read_json_file(V4_REWARD_OPPORTUNITY_DB_READ_MODEL_PATH)
    reward_router = _read_json_file(V4_REWARD_ROUTER_TELEMETRY_PATH)
    reward_llm_meta = _read_json_file(V4_REWARD_LLM_COMMENTARY_META_PATH)
    reward_llm_text = _read_text_file(V4_REWARD_LLM_COMMENTARY_PATH)
    allocation_reward_bridge = _read_json_file(SHADOW_V4_ALLOCATION_REWARD_BRIDGE_PATH)
    shadow_db = _read_json_file(SHADOW_CLOSED_DB_READ_MODEL_PATH)
    shadow_v4_legacy = _read_json_file(SHADOW_V4_LEGACY_COMPARISON_PATH)
    shadow_v4_db = _read_json_file(SHADOW_V4_DB_COMPARISON_PATH)

    reports = [
        _report_card(
            "v4_closed",
            "V4 Closed Trades",
            "execution",
            V4_CLOSED_TRADES_DB_READ_MODEL_PATH,
            V4_DB_MIGRATION_PARITY_REPORT_PATH,
            "parity_candidate",
            ["V4 kapanış read-model; mevcut V4 UI kaynağına terfi için parity raporu gerekir."],
        ),
        _report_card(
            "shadow_closed",
            "Shadow Closed Trades",
            "shadow",
            SHADOW_CLOSED_DB_READ_MODEL_PATH,
            None,
            "parallel_evidence",
            ["Shadow closed DB read-model; legacy shadow çalışma mantığı korunur."],
        ),
        _report_card(
            "v4_reward_opportunity",
            "V4 Reward Opportunity",
            "execution",
            V4_REWARD_OPPORTUNITY_DB_READ_MODEL_PATH,
            None,
            "parallel_evidence",
            ["Kazanan işlemlerde MFE/R, realized R, reward capture ve TP2 kaçırma ölçümü."],
        ),
        _report_card(
            "v4_reward_router_telemetry",
            "V4 Reward Router Telemetry",
            "execution",
            V4_REWARD_ROUTER_TELEMETRY_PATH,
            None,
            "parallel_evidence",
            ["Canlı aksiyon üretmeden reward-router önerilerini ve gerekçelerini gösterir."],
        ),
        _report_card(
            "shadow_v4_allocation_reward_bridge",
            "Shadow V4 Allocation Reward Bridge",
            "cross_layer",
            SHADOW_V4_ALLOCATION_REWARD_BRIDGE_PATH,
            None,
            "parallel_evidence",
            ["Shadow edge, V4 execution ve reward capture kanıtlarını report-only bridge olarak birleştirir."],
        ),
        _report_card(
            "shadow_vs_v4",
            "Shadow -> V4 Comparison",
            "cross_layer",
            SHADOW_V4_DB_COMPARISON_PATH,
            SHADOW_V4_LEGACY_COMPARISON_PATH,
            "experimental_not_promotable",
            ["Şu an DB candidate legacy semantikle eşleşmiyor; UI/policy kaynağı yapılamaz."],
        ),
        _report_card(
            "coverage",
            "DB Report Coverage Audit",
            "architecture",
            DB_REPORT_COVERAGE_AUDIT_PATH,
            None,
            "evidence",
            ["Hangi research scriptinin DB kullandığını ve hangisinin dosya okuduğunu gösterir."],
        ),
        _report_card(
            "duckdb_canonical",
            "Canonical DuckDB Build",
            "data_lake",
            CANONICAL_DUCKDB_REPORT_PATH,
            None,
            "foundation",
            ["DuckDB canonical/raw view build raporu."],
        ),
        _report_card(
            "duckdb_smoke",
            "DuckDB / Parquet Smoke",
            "data_lake",
            DUCKDB_SMOKE_REPORT_PATH,
            None,
            "foundation",
            ["Partition/DuckDB/Parquet smoke raporu."],
        ),
    ]

    legacy_rows = shadow_v4_legacy.get("rows_total")
    db_rows = shadow_v4_db.get("rows_total")
    shadow_v4_status = "blocked"
    if legacy_rows is not None and db_rows is not None:
        if shadow_v4_legacy.get("counts") == shadow_v4_db.get("counts"):
            shadow_v4_status = "parity_ok"
        elif shadow_v4_db.get("counts"):
            shadow_v4_status = "semantic_mismatch"

    payload = {
        "ok": True,
        "updated_at": time.time(),
        "schema_version": "db_report_lab_v1",
        "mode": "read_only_report_lab",
        "architecture": {
            "path": DB_REPORT_MIGRATION_ARCHITECTURE_PATH,
            "meta": _file_meta(DB_REPORT_MIGRATION_ARCHITECTURE_PATH),
            "promotion_chain": [
                "live_producers",
                "data_lake_mirror",
                "canonical_db_views",
                "db_read_models",
                "parity_lab",
                "ui_api_promotion",
                "policy_promotion",
            ],
        },
        "summary": {
            "duckdb_path": canonical.get("db_path"),
            "duckdb_view_count": len(canonical.get("datasets") or {}) + len(canonical.get("canonical_views") or {}),
            "coverage_scripts_scanned": _nested(coverage, "summary", "script_count"),
            "coverage_db_scripts": _nested(coverage, "summary", "db_backed_or_db_using_scripts"),
            "coverage_no_db_scripts": _nested(coverage, "summary", "no_db_usage_detected_scripts"),
            "v4_closed_rows": _nested(canonical, "checks", "closed_rows"),
            "shadow_closed_rows": _nested(shadow_db, "parity", "db_closed_count"),
            "shadow_v4_legacy_rows": legacy_rows,
            "shadow_v4_db_rows": db_rows,
            "shadow_v4_status": shadow_v4_status,
            "hot_path_impact": "none",
            "reward_closed_total": _nested(reward_db, "summary", "closed_total"),
            "reward_capture_ratio": _nested(reward_db, "summary", "avg_reward_capture_ratio_wins"),
            "reward_early_exit_candidates": _nested(reward_db, "summary", "early_exit_candidates"),
            "reward_starved_candidates": _nested(reward_db, "summary", "reward_starved_candidates"),
            "reward_tp2_reached_not_tp2": _nested(reward_db, "summary", "tp2_reached_but_not_closed_tp2"),
            "reward_router_decisions": _nested(reward_router, "summary", "decision_count"),
            "reward_router_high_strength": _nested(reward_router, "summary", "high_strength"),
            "reward_router_medium_strength": _nested(reward_router, "summary", "medium_strength"),
            "bridge_probe_candidates": _nested(allocation_reward_bridge, "summary", "probe_candidates"),
            "bridge_reward_high_review_groups": _nested(allocation_reward_bridge, "summary", "reward_high_review_groups"),
        },
        "parity": {
            "v4": {
                "ok": v4_parity.get("ok"),
                "status": v4_parity.get("status"),
                "updated_at": v4_parity.get("updated_at"),
                "diff": v4_parity.get("diff") if isinstance(v4_parity.get("diff"), dict) else {},
                "next_gate": v4_parity.get("next_gate") if isinstance(v4_parity.get("next_gate"), dict) else {},
            },
            "shadow": shadow_db.get("parity") if isinstance(shadow_db, dict) else {},
            "shadow_vs_v4": {
                "status": shadow_v4_status,
                "legacy_rows": legacy_rows,
                "db_rows": db_rows,
                "row_delta": _count_delta(db_rows, legacy_rows),
                "relation_delta": _relation_delta(shadow_v4_legacy, shadow_v4_db),
            },
        },
        "reports": reports,
        "reward_opportunity": {
            "meta": _file_meta(V4_REWARD_OPPORTUNITY_DB_READ_MODEL_PATH),
            "summary": reward_db.get("summary") if isinstance(reward_db.get("summary"), dict) else {},
            "by_engine": reward_db.get("by_engine") if isinstance(reward_db.get("by_engine"), dict) else {},
            "examples": {
                "early_exit": reward_db.get("early_exit_examples", [])[:10] if isinstance(reward_db.get("early_exit_examples"), list) else [],
                "reward_starved": reward_db.get("reward_starved_examples", [])[:10] if isinstance(reward_db.get("reward_starved_examples"), list) else [],
                "tp2_reached_not_tp2": reward_db.get("tp2_reached_not_tp2_examples", [])[:10] if isinstance(reward_db.get("tp2_reached_not_tp2_examples"), list) else [],
            },
            "source": reward_db.get("source") if isinstance(reward_db.get("source"), dict) else {},
        },
        "reward_router": {
            "meta": _file_meta(V4_REWARD_ROUTER_TELEMETRY_PATH),
            "summary": reward_router.get("summary") if isinstance(reward_router.get("summary"), dict) else {},
            "decisions": reward_router.get("decisions", [])[:40] if isinstance(reward_router.get("decisions"), list) else [],
            "policy_context": reward_router.get("policy_context") if isinstance(reward_router.get("policy_context"), dict) else {},
            "source": reward_router.get("source") if isinstance(reward_router.get("source"), dict) else {},
            "mode": reward_router.get("mode"),
            "writes_to_live_system": reward_router.get("writes_to_live_system"),
        },
        "allocation_reward_bridge": {
            "meta": _file_meta(SHADOW_V4_ALLOCATION_REWARD_BRIDGE_PATH),
            "summary": allocation_reward_bridge.get("summary") if isinstance(allocation_reward_bridge.get("summary"), dict) else {},
            "mode": allocation_reward_bridge.get("mode"),
            "writes_to_live_system": allocation_reward_bridge.get("writes_to_live_system"),
            "policy_alignment": allocation_reward_bridge.get("policy_alignment", [])[:12] if isinstance(allocation_reward_bridge.get("policy_alignment"), list) else [],
            "recovery_watch": allocation_reward_bridge.get("recovery_watch", [])[:20] if isinstance(allocation_reward_bridge.get("recovery_watch"), list) else [],
            "reward_capture_bridge": allocation_reward_bridge.get("reward_capture_bridge", [])[:20] if isinstance(allocation_reward_bridge.get("reward_capture_bridge"), list) else [],
            "operator_reading": allocation_reward_bridge.get("operator_reading", []) if isinstance(allocation_reward_bridge.get("operator_reading"), list) else [],
        },
        "reward_llm_commentary": {
            "meta": reward_llm_text.get("meta"),
            "model": reward_llm_meta.get("model"),
            "status": reward_llm_meta.get("status"),
            "mode": reward_llm_meta.get("mode"),
            "writes_to_live_system": reward_llm_meta.get("writes_to_live_system"),
            "ok": bool(reward_llm_text.get("ok")),
            "text": reward_llm_text.get("text", ""),
            "truncated": reward_llm_text.get("truncated", False),
            "source": reward_llm_meta.get("source") if isinstance(reward_llm_meta.get("source"), dict) else {},
            "error": reward_llm_text.get("error") or reward_llm_meta.get("error"),
        },
    }
    return payload


def _run(cmd: list[str], timeout: float = 5.0) -> dict[str, Any]:
    started = time.time()
    try:
        p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        return {
            "returncode": p.returncode,
            "stdout": p.stdout[-4000:],
            "stderr": p.stderr[-4000:],
            "latency_ms": round((time.time() - started) * 1000, 2),
        }
    except Exception as exc:
        return {"returncode": -1, "stdout": "", "stderr": str(exc), "latency_ms": round((time.time() - started) * 1000, 2)}


def _read_json_file(path: str) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            data.setdefault("ok", True)
            return data
        return {"ok": False, "error": "json_payload_not_object", "path": path}
    except Exception as exc:
        return {"ok": False, "error": "json_unavailable", "path": path, "message": str(exc)}


def _read_text_file(path: str, max_chars: int = 30000) -> dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            text = handle.read(max_chars + 1)
        truncated = len(text) > max_chars
        if truncated:
            text = text[:max_chars]
        return {"ok": True, "path": path, "text": text, "truncated": truncated, "meta": _file_meta(path)}
    except Exception as exc:
        return {"ok": False, "path": path, "text": "", "truncated": False, "error": str(exc), "meta": _file_meta(path)}


def _normalize_schema_contract(data: dict[str, Any]) -> dict[str, Any]:
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    if "critical" not in data:
        data["critical"] = summary.get("critical") or summary.get("critical_issues") or 0
    if "warnings" not in data:
        data["warnings"] = summary.get("warnings") or summary.get("warning_issues") or 0
    if "ok" not in data:
        data["ok"] = not data.get("critical")
    if "status" not in data:
        data["status"] = "ok" if data.get("ok") else "failed"
    return data


def _normalize_risk_router(data: dict[str, Any]) -> dict[str, Any]:
    sample = data.get("sample") if isinstance(data.get("sample"), dict) else {}
    for key in ("matched_closed", "unmatched_closed", "closed", "closed_raw"):
        if key not in data and key in sample:
            data[key] = sample.get(key)
    if "ok" not in data:
        data["ok"] = data.get("matched_closed") is not None or bool(data.get("tables"))
    if "status" not in data:
        data["status"] = "ok" if data.get("ok") else "missing"
    return data


def _disk_usage(path: str) -> dict[str, Any]:
    try:
        usage = shutil.disk_usage(path)
        return {
            "path": path,
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "used_pct": round((usage.used / usage.total) * 100, 2) if usage.total else None,
        }
    except Exception as exc:
        return {"path": path, "error": str(exc)}


def _file_inventory(root: str) -> dict[str, Any]:
    rows = []
    total = 0
    try:
        for path in glob.glob(os.path.join(root, "*")):
            if not os.path.isfile(path):
                continue
            size = os.path.getsize(path)
            total += size
            rows.append({"path": path, "name": os.path.basename(path), "size_bytes": size, "updated_at": os.path.getmtime(path)})
        rows.sort(key=lambda row: row["size_bytes"], reverse=True)
        return {"ok": True, "root": root, "files": len(rows), "total_bytes": total, "rows": rows}
    except Exception as exc:
        return {"ok": False, "root": root, "error": str(exc), "rows": []}


def _partition_inventory(root: str) -> dict[str, Any]:
    datasets = []
    total_files = 0
    total_bytes = 0
    try:
        for dataset in sorted(glob.glob(os.path.join(root, "*"))):
            if not os.path.isdir(dataset):
                continue
            files = glob.glob(os.path.join(dataset, "*.jsonl"))
            size = sum(os.path.getsize(path) for path in files if os.path.isfile(path))
            mtimes = [os.path.getmtime(path) for path in files if os.path.isfile(path)]
            total_files += len(files)
            total_bytes += size
            datasets.append(
                {
                    "dataset": os.path.basename(dataset),
                    "path": dataset,
                    "files": len(files),
                    "bytes": size,
                    "updated_at": max(mtimes) if mtimes else None,
                }
            )
        datasets.sort(key=lambda row: row["bytes"], reverse=True)
        return {"ok": True, "root": root, "datasets": len(datasets), "files": total_files, "total_bytes": total_bytes, "rows": datasets}
    except Exception as exc:
        return {"ok": False, "root": root, "error": str(exc), "rows": []}


def _systemctl_cmd(item: dict[str, Any], action: str, unit: str) -> list[str]:
    if item.get("scope") == "user":
        return ["systemctl", "--user", action, unit]
    return ["sudo", "-n", "systemctl", action, unit]


def _systemctl_show(item: dict[str, Any], unit: str) -> dict[str, Any]:
    if not unit:
        return {}
    cmd = _systemctl_cmd(item, "show", unit) + ["-p", "ActiveState", "-p", "SubState", "-p", "Result", "-p", "ExecMainStatus", "-p", "ActiveEnterTimestamp", "-p", "InactiveEnterTimestamp"]
    res = _run(cmd)
    out: dict[str, Any] = {"ok": res["returncode"] == 0}
    for line in res.get("stdout", "").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k] = v
    if not out["ok"]:
        out["error"] = res.get("stderr") or res.get("stdout")
    return out


def _latest_log(glob_pattern: str | None) -> str | None:
    if not glob_pattern:
        return None
    matches = glob.glob(glob_pattern)
    if not matches:
        return None
    return max(matches, key=lambda p: os.path.getmtime(p))


def _tail_file(path: str, lines: int) -> str:
    try:
        p = subprocess.run(["tail", "-n", str(lines), path], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=4)
        return p.stdout if p.returncode == 0 else p.stderr
    except Exception as exc:
        return str(exc)


def _journal_tail(unit: str, lines: int, user: bool = False) -> str:
    cmd = ["journalctl"]
    if user:
        cmd.append("--user")
    cmd += ["-u", unit, "-n", str(lines), "--no-pager"]
    res = _run(cmd, timeout=5)
    return res.get("stdout") or res.get("stderr") or ""


def _read_pipeline_log(item: dict[str, Any], lines: int) -> dict[str, Any]:
    path = _latest_log(item.get("log_glob"))
    if path:
        return {"source": path, "text": _tail_file(path, lines)}
    unit = item.get("log_unit") or item.get("unit")
    if unit:
        return {"source": f"journalctl:{unit}", "text": _journal_tail(unit, lines, item.get("scope") == "user")}
    return {"source": None, "text": "Log kaynagi bulunamadi."}


def _pipeline_status(pipeline_id: str, item: dict[str, Any]) -> dict[str, Any]:
    service = _systemctl_show(item, item.get("unit", "")) if item.get("scope") != "log_only" else {}
    timer = _systemctl_show(item, item.get("timer", "")) if item.get("timer") else {}
    log_path = _latest_log(item.get("log_glob"))
    log_mtime = os.path.getmtime(log_path) if log_path else None
    artifact = item.get("artifact")
    artifact_mtime = os.path.getmtime(artifact) if artifact and os.path.exists(artifact) else None
    running = (
        service.get("ActiveState") == "active"
        or service.get("ActiveState") == "activating"
        or service.get("SubState") in {"running", "start", "activating"}
    )
    return {
        "id": pipeline_id,
        "label": item["label"],
        "kind": item.get("kind"),
        "scope": item.get("scope"),
        "unit": item.get("unit"),
        "timer": item.get("timer"),
        "service": service,
        "timer_status": timer,
        "running": running,
        "last_result": service.get("Result"),
        "exec_status": service.get("ExecMainStatus"),
        "log_path": log_path,
        "log_updated_at": log_mtime,
        "artifact": artifact,
        "artifact_updated_at": artifact_mtime,
        "note": item.get("note"),
        "can_start": item.get("scope") in {"system", "user"},
    }


def _http_probe(url: str | None) -> dict[str, Any]:
    if not url:
        return {}
    started = time.time()
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json,text/html,*/*"})
        with urllib.request.urlopen(req, timeout=2.5) as res:
            res.read(256)
            return {
                "ok": 200 <= res.status < 500,
                "status": res.status,
                "latency_ms": round((time.time() - started) * 1000, 2),
            }
    except urllib.error.HTTPError as exc:
        return {
            "ok": exc.code < 500,
            "status": exc.code,
            "latency_ms": round((time.time() - started) * 1000, 2),
            "error": str(exc),
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": None,
            "latency_ms": round((time.time() - started) * 1000, 2),
            "error": str(exc),
        }


def _critical_service_status(service_id: str, item: dict[str, Any]) -> dict[str, Any]:
    service = _systemctl_show(item, item.get("unit", ""))
    timer = _systemctl_show(item, item.get("timer", "")) if item.get("timer") else {}
    endpoint = _http_probe(item.get("endpoint"))
    service_state = service.get("ActiveState") or "-"
    service_sub = service.get("SubState") or "-"
    timer_state = timer.get("ActiveState") or ("-" if not item.get("timer") else "missing")
    unit_ok = service_state in {"active", "activating"} or (service_state == "inactive" and service.get("Result") == "success")
    timer_ok = not item.get("timer") or timer_state in {"active", "activating"}
    endpoint_ok = endpoint.get("ok", True)
    if service_state == "failed" or not endpoint_ok:
        health = "bad"
    elif not unit_ok or not timer_ok:
        health = "warn"
    else:
        health = "ok"
    return {
        "id": service_id,
        "label": item["label"],
        "group": item.get("group") or "-",
        "scope": item.get("scope"),
        "unit": item.get("unit"),
        "timer": item.get("timer"),
        "health": health,
        "service": service,
        "timer_status": timer,
        "endpoint": endpoint,
        "note": item.get("note"),
        "state": service_state,
        "substate": service_sub,
        "timer_state": timer_state,
        "result": service.get("Result"),
        "exec_status": service.get("ExecMainStatus"),
    }


def _proxy_json(upstream: Upstream, path: str, query: str = "") -> Response:
    safe_path = "/".join(urllib.parse.quote(part) for part in path.split("/"))
    url = f"{upstream.base_url}/{safe_path}"
    if query:
        url = f"{url}?{query}"
    started = time.time()
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=upstream.timeout) as res:
            raw = res.read()
            content_type = res.headers.get("Content-Type") or "application/json"
            status = res.status
    except urllib.error.HTTPError as exc:
        raw = exc.read() or json.dumps({"ok": False, "error": str(exc)}).encode("utf-8")
        content_type = exc.headers.get("Content-Type") or "application/json"
        status = exc.code
    except Exception as exc:
        return jsonify(
            {
                "ok": False,
                "error": "upstream_unreachable",
                "upstream": upstream.name,
                "url": url,
                "message": str(exc),
                "latency_ms": round((time.time() - started) * 1000, 2),
            }
        ), 502
    response = Response(raw, status=status, content_type=content_type)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-UI-Upstream"] = upstream.name
    response.headers["X-UI-Upstream-Latency-Ms"] = str(round((time.time() - started) * 1000, 2))
    return response


app = create_app()


if __name__ == "__main__":
    host = os.environ.get("UI_HOST", "0.0.0.0")
    port = int(os.environ.get("UI_PORT", "8740"))
    app.run(host=host, port=port)
