from __future__ import annotations

import importlib.util
import inspect
import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from jinja2 import FileSystemLoader

from research_lab.alpha_program_v1 import cpc_explosion_target_path as tp

UI_DIR = Path(__file__).resolve().parents[1] / "ui"
APP_PATH = UI_DIR / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_app_explosion_targets", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)

NODE = shutil.which("node")
DECISION = 1_790_000_099_999


def _hyp(hid, *, cohort="ELIGIBLE", direction="long", risk="FRESH", symbol="AAAUSDT", index=0, state="FROZEN"):
    decision = DECISION + index * 300_000
    frozen = state == "FROZEN"
    return {
        "hypothesis_id": hid, "episode_id": f"e-{hid}", "cohort": cohort, "direction": direction,
        "symbol": symbol, "state": state, "unavailable_reasons": [] if frozen else ["bbo_unavailable:missing"],
        "opening_observation": {"decision_time": decision, "late_entry_risk": risk, "total_score": 0.8},
        "entry": {"price": 1.0125 if frozen else None, "time_ms": decision + 27_000 if frozen else None,
                  "side_basis": "ask", "bbo": {"spread_bps": 2.0, "age_ms": 300}},
        "stop_price": 1.0105 if frozen else None, "target_price": 1.0165 if frozen else None,
        "risk": {"r_distance": 0.002 if frozen else None}, "horizon_end_ms": decision + 14_400_000,
        "path_coverage": {"observed_window": {"blind_prefix_ms": 33_000, "blind_suffix_ms": 27_000}},
    }


def golden_latest(now_ms: int) -> dict:
    """A latest.json built with the producer's own pure functions (guards key drift)."""
    hyps = [_hyp("h1", index=0), _hyp("h2", direction="short", risk="MATURE", symbol="BBBUSDT", index=1),
            _hyp("h3", risk="EXTENDED", symbol="CCCUSDT", index=2), _hyp("h4", symbol="DDDUSDT", index=3),
            _hyp("h5", symbol="EEEUSDT", index=4, state="UNAVAILABLE"),
            _hyp("i1", cohort="INELIGIBLE", symbol="FFFUSDT", index=5)]
    outcomes = [
        {"hypothesis_id": "h1", "outcome_id": "h1", "state": tp.OBSERVED_TARGET_FIRST,
         "first_observed_hit_level": "TARGET", "first_observed_hit_bar_close_ms": DECISION + 600_000,
         "observed_hit_offset_ms": {"min": 120_000, "max": 179_999},
         "realized_r_gross": 2.0, "mfe_r": 2.1, "mae_r": -0.4,
         "checkpoints": {"5m": {"state": "OPEN", "mark_r": 0.3, "realized_r": None},
                         "4h": {"state": tp.OBSERVED_TARGET_FIRST, "mark_r": None, "realized_r": 2.0}}},
        {"hypothesis_id": "h2", "outcome_id": "h2", "state": tp.OBSERVED_STOP_FIRST,
         "realized_r_gross": -1.0, "first_observed_hit_level": "STOP",
         "first_observed_hit_bar_close_ms": DECISION + 900_000},
        {"hypothesis_id": "h3", "outcome_id": "h3", "state": tp.AMBIGUOUS,
         "first_observed_hit_level": "BOTH_SAME_BAR"},
        {"hypothesis_id": "h5", "outcome_id": "h5", "state": tp.UNAVAILABLE, "reason": "bbo_unavailable:missing"},
    ]
    events = [{"role": "ATTACHED", "cohort": "ELIGIBLE", "episode_id": "e-h1"}] * 3
    cfg = tp.load_config(Path(__file__).resolve().parents[2] / "research_lab" / "config"
                         / "cpc_explosion_target_path_v1.json")
    return {
        "schema_version": tp.LATEST_SCHEMA, "updated_at_ms": now_ms, "decision_time": DECISION,
        "knowledge_cutoff_ms": DECISION + 10_000, "knowledge_ready_ms": DECISION + 20_000,
        "config_sha256": "a" * 64, "window_days": 7,
        "geometry": {"version": "ATR1_STOP_2R_TARGET_4H_V1", "risk_atr_multiple": 1.0, "stop_r": 1.0,
                     "target_r": 2.0, "horizon_ms": 14_400_000, "entry_basis": "Long ask / Short bid",
                     "path_bars": "public 1m, strictly after entry",
                     "notes": "1 ATR = 1R is an experimental proxy, not the live CPC structural stop",
                     "secret_geometry": "drop-me"},
        "episode": {"quiet_reset_ms": 3_600_000, "track_ineligible": True},
        "checkpoints_ms": [300_000, 900_000, 3_600_000, 14_400_000],
        "cohorts": tp.summarize(hyps, outcomes, events),
        "recent": tp.recent_rows(hyps, outcomes, events, limit=40, now_ms=now_ms, cfg=cfg),
        "job": {"state": "DEGRADED", "degraded_reasons": ["tracking_fetch_errors"], "duration_ms": 900,
                "episodes": {"triggers_seen": 9, "opened": 2, "attached": 7, "duplicates": 0,
                             "deferred_by_cap": 0, "deferred_symbols": ["X"], "eligible_triggers": 8,
                             "ineligible_triggers": 1},
                "entry_bbo": {"requested": True, "error": None, "quotes": 500, "frozen": 2,
                              "unavailable": 0, "pending": 1},
                "entry_pending": {"pending_before": 1, "retried": 1, "frozen_after_retry": 1,
                                  "new_pending": 0, "exhausted": 0, "still_pending": 0,
                                  "deferred_late": 0},
                "repair": {"opened_events_restored": 1},
                "tracking": {"open": 4, "due": 4, "polled": 4, "backlog": 0, "requests": 4, "deadline_hit": False,
                             "rate_limited": False, "terminal_written": 1, "still_pending": 3,
                             "fetch_errors": {"transport:URLError": 2},
                             "states": {tp.OBSERVED_TARGET_FIRST: 1}}},
        "api_key": "must-not-leak", "execution_authority": "LIVE", "raw_bars": [1, 2, 3],
    }


class TargetPayloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self._orig = APP.CPC_EXPLOSION_TARGET_LATEST
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        APP.CPC_EXPLOSION_TARGET_LATEST = Path(self._tmp.name) / "target_latest.json"
        self.addCleanup(lambda: setattr(APP, "CPC_EXPLOSION_TARGET_LATEST", self._orig))

    def write(self, value) -> None:
        APP.CPC_EXPLOSION_TARGET_LATEST.write_text(json.dumps(value), encoding="utf-8")

    def test_missing_file_is_unavailable_never_invented(self) -> None:
        payload = APP.cpc_explosion_target_payload()
        self.assertFalse(payload["available"])
        self.assertEqual("missing", payload["reason"])
        self.assertEqual([], payload["recent"])
        self.assertEqual({}, payload["cohorts"]["ELIGIBLE"]["total"])
        self.assertIsNone(payload["job"]["state"])

    def test_labels_and_authority_are_constants_of_the_projection(self) -> None:
        self.write(golden_latest(int(time.time() * 1000)))
        payload = APP.cpc_explosion_target_payload()
        for key, want in (("read_only", True), ("research_only", True), ("gross_only", True),
                          ("costs_proven", False), ("not_an_execution_signal", True),
                          ("runtime_authority", "NONE"), ("execution_authority", "NONE"),
                          ("eligible_for_execution", False), ("economic_validation", "NONE")):
            self.assertEqual(want, payload[key], key)          # the file's execution_authority="LIVE" is ignored

    def test_counts_pass_through_and_nothing_else_leaks(self) -> None:
        now = int(time.time() * 1000)
        self.write(golden_latest(now))
        payload = APP.cpc_explosion_target_payload()
        eligible = payload["cohorts"]["ELIGIBLE"]
        total = eligible["total"]
        self.assertEqual((5, 1, 1, 1, 1, 1),
                         (total["hypotheses"], total[tp.OBSERVED_TARGET_FIRST],
                          total[tp.OBSERVED_STOP_FIRST], total["AMBIGUOUS_SAME_BAR"],
                          total["OPEN"], total["unavailable"]))
        self.assertEqual(3, total["path_observed"])
        self.assertAlmostEqual(0.5, total["observed_target_first_rate"])
        self.assertEqual(2, len(total["observed_target_first_wilson95"]))
        self.assertEqual(3, eligible["attached_triggers"])
        self.assertEqual({"long", "short"}, set(eligible["by_direction"]))
        self.assertEqual({"FRESH", "EXTENDED", "MATURE", "UNKNOWN"}, set(eligible["by_late_entry_risk"]))
        self.assertEqual(1, payload["cohorts"]["INELIGIBLE"]["total"]["hypotheses"])
        self.assertEqual(1, payload["cohorts"]["INELIGIBLE"]["episodes"])
        rows = {r["symbol"]: r for r in payload["recent"]}
        first = rows["AAAUSDT"]
        for key in ("entry_price", "stop_price", "target_price", "status",
                    "first_observed_hit_bar_close_ms", "observed_hit_offset_ms_max",
                    "blind_prefix_ms", "blind_suffix_ms", "mfe_r", "mae_r", "cohort",
                    "direction", "late_entry_risk"):
            self.assertIn(key, first, key)
        self.assertEqual(tp.OBSERVED_TARGET_FIRST, first["status"])
        self.assertEqual("OPEN", first["checkpoints"]["5m"]["state"])
        self.assertIsNone(rows["EEEUSDT"]["entry_price"])                          # unavailable stays unavailable
        blob = json.dumps(payload)
        for leaked in ("api_key", "must-not-leak", "raw_bars", "secret_geometry", "drop-me", "deferred_symbols",
                       "episode_id"):
            self.assertNotIn(leaked, blob)
        self.assertEqual("DEGRADED", payload["job"]["state"])
        self.assertEqual({"transport:URLError": 2}, payload["job"]["tracking"]["fetch_errors"])
        self.assertEqual(4, payload["job"]["tracking"]["open"])
        self.assertEqual(1, payload["job"]["entry_pending"]["frozen_after_retry"])
        self.assertEqual(1, payload["job"]["repair"]["opened_events_restored"])
        self.assertFalse(payload["stale"])
        self.assertIn("not the live CPC structural stop", payload["geometry"]["notes"])
        self.assertEqual("CONDITIONAL_ON_OBSERVED_FULL_1M_BARS", payload["contract"]["outcome_claim"])
        self.assertTrue(payload["contract"]["not_absolute_first_hit"])

    def test_payload_is_bounded(self) -> None:
        value = golden_latest(int(time.time() * 1000))
        value["recent"] = [dict(value["recent"][0], hypothesis_id=f"h{i}", extra=[1] * 50,
                                checkpoints={f"c{j}": {"state": "OPEN", "mark_r": 0.1} for j in range(20)})
                           for i in range(120)]
        value["job"]["degraded_reasons"] = [f"reason-{i}" for i in range(50)]
        value["job"]["tracking"]["fetch_errors"] = {f"e{i}": i for i in range(50)}
        value["checkpoints_ms"] = list(range(50))
        self.write(value)
        payload = APP.cpc_explosion_target_payload()
        self.assertEqual(40, len(payload["recent"]))
        self.assertTrue(all(len(r["checkpoints"]) <= 6 and "extra" not in r for r in payload["recent"]))
        self.assertLessEqual(len(payload["job"]["degraded_reasons"]), 8)
        self.assertLessEqual(len(payload["job"]["tracking"]["fetch_errors"]), 8)
        self.assertLessEqual(len(payload["checkpoints_ms"]), 6)

    def test_nested_values_cannot_pass_scalar_fields(self) -> None:
        value = golden_latest(int(time.time() * 1000))
        value["recent"][0]["symbol"] = {"nested": "object"}
        value["recent"][0]["reason"] = "x" * 1000
        value["cohorts"]["ELIGIBLE"]["total"]["hypotheses"] = [1, 2, 3]
        self.write(value)
        payload = APP.cpc_explosion_target_payload()
        self.assertIsNone(payload["recent"][0]["symbol"])
        self.assertLessEqual(len(payload["recent"][0]["reason"]), 160)
        self.assertIsNone(payload["cohorts"]["ELIGIBLE"]["total"]["hypotheses"])

    def test_stale_corrupt_and_oversized_files_are_flagged(self) -> None:
        self.write(golden_latest(int(time.time() * 1000) - 3_600_000))
        payload = APP.cpc_explosion_target_payload()
        self.assertTrue(payload["stale"])
        self.assertEqual("STALE", payload["job"]["effective_state"])
        APP.CPC_EXPLOSION_TARGET_LATEST.write_text("{not json", encoding="utf-8")
        self.assertEqual("unreadable", APP.cpc_explosion_target_payload()["reason"])
        APP.CPC_EXPLOSION_TARGET_LATEST.write_text(json.dumps({"pad": "x" * (APP.CPC_EXPLOSION_MAX_BYTES + 10)}),
                                                   encoding="utf-8")
        self.assertEqual("oversized", APP.cpc_explosion_target_payload()["reason"])


class TargetRouteAndPageTests(unittest.TestCase):
    def test_route_is_get_only_no_store_and_isolated_from_heavy_paths(self) -> None:
        client = APP.app.test_client()
        response = client.get("/api/cpc/explosion/targets")
        self.assertEqual(200, response.status_code)
        self.assertEqual("no-store", response.headers.get("Cache-Control"))
        payload = response.get_json()
        self.assertEqual(("NONE", False), (payload["execution_authority"], payload["eligible_for_execution"]))
        for method in ("post", "put", "delete", "patch"):
            self.assertEqual(405, getattr(client, method)("/api/cpc/explosion/targets").status_code)
        for heavy in (APP.build_snapshot, APP.cpc_overview_payload, APP.telemetry_overview_payload,
                      APP.cpc_explosion_payload):
            source = inspect.getsource(heavy).lower()
            self.assertNotIn("target_path", source, f"{heavy.__name__} must not read the target-path model")
            self.assertNotIn("explosion_target", source)

    def test_existing_explosion_endpoint_is_unchanged_by_the_new_lane(self) -> None:
        keys = set(APP.cpc_explosion_payload())
        self.assertEqual({"ok", "read_only", "research_only", "experimental", "runtime_authority",
                          "execution_authority", "eligible_for_execution", "hypothesis_label", "updated_at",
                          "job", "latest"}, keys)

    def test_main_v4_page_does_not_load_the_target_panel(self) -> None:
        for relative in ("templates/index.html", "static/app.js", "index.html"):
            path = UI_DIR / relative
            if path.exists():
                self.assertNotIn("explosion/targets", path.read_text(encoding="utf-8"), relative)

    def test_telemetry_page_shows_the_labelled_research_panel(self) -> None:
        client = APP.app.test_client()
        original = APP.app.jinja_loader
        APP.app.jinja_loader = FileSystemLoader(str(UI_DIR / "templates"))
        try:
            response = client.get("/telemetry")
        finally:
            APP.app.jinja_loader = original
        self.assertEqual(200, response.status_code)
        html = response.get_data(as_text=True)
        for needle in ("PAUSED", "Geçmiş kayıtlar korunuyor", "Yarım kalan araştırma hipotezleri", '/#successor'):
            self.assertIn(needle, html, needle)
        self.assertNotIn('<script', html)
        script = (UI_DIR / "static" / "telemetry.js").read_text(encoding="utf-8")
        self.assertIn('fetchJson("/api/cpc/explosion/targets")', script)
        self.assertIn("renderTargets", script)
        self.assertIn("Promise.allSettled", script)
        for field in ("entry_price", "stop_price", "target_price", "AMBIGUOUS_SAME_BAR",
                      "OBSERVED_NEITHER_THROUGH_LAST_FULL_BAR", "observed_target_first_rate",
                      "by_direction", "by_late_entry_risk", "attached_triggers"):
            self.assertIn(field, script, field)
        for label in ("FRESH", "EXTENDED", "MATURE", "Long", "Short"):
            self.assertIn(label, script, label)


HARNESS = r"""
const fs = require("fs");
const [, , scriptPath, payloadPath] = process.argv;
const elements = {};
const element = (id) => elements[id] || (elements[id] = {
  id, textContent: "", innerHTML: "", classList: {toggle() {}, add() {}},
});
global.document = {getElementById: element};
const payload = JSON.parse(fs.readFileSync(payloadPath, "utf8"));
global.fetch = async (url) => {
  const path = url.split("?")[0];
  if (path === "/api/cpc/explosion/targets") {
    if (payload.__fail) return {ok: false, status: 500, json: async () => ({})};
    return {ok: true, status: 200, json: async () => payload};
  }
  return {ok: false, status: 503, json: async () => ({})};
};
global.setInterval = () => 0;
global.window = global;
eval(fs.readFileSync(scriptPath, "utf8"));
setTimeout(() => {
  const out = {};
  for (const id of ["targetCards", "targetBreakdown", "targetIneligible", "targetRows", "targetNotice",
                    "targetGeometry", "targetUpdated", "pageHealth"]) out[id] = element(id).innerHTML || element(id).textContent;
  process.stdout.write(JSON.stringify(out));
}, 50);
"""


@unittest.skipUnless(NODE, "node is not installed")
class TargetPanelRenderTests(unittest.TestCase):
    def render(self, payload: dict) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            harness, data = Path(tmp) / "harness.js", Path(tmp) / "payload.json"
            harness.write_text(HARNESS, encoding="utf-8")
            data.write_text(json.dumps(payload), encoding="utf-8")
            done = subprocess.run([NODE, str(harness), str(UI_DIR / "static" / "telemetry.js"), str(data)],
                                  capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(0, done.returncode, done.stderr)
        return json.loads(done.stdout)

    def test_panel_renders_counts_rate_geometry_rows_and_labels(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        original = APP.CPC_EXPLOSION_TARGET_LATEST
        APP.CPC_EXPLOSION_TARGET_LATEST = Path(tmp.name) / "latest.json"
        self.addCleanup(lambda: setattr(APP, "CPC_EXPLOSION_TARGET_LATEST", original))
        APP.CPC_EXPLOSION_TARGET_LATEST.write_text(json.dumps(golden_latest(int(time.time() * 1000))), encoding="utf-8")
        out = self.render(APP.cpc_explosion_target_payload())
        cards = out["targetCards"]
        for needle in ("İş Sağlığı", "DEGRADED", "Episode (uygun)", "Yolu gözlenen",
                       "Gözlenen hedef önce", "Gözlenen stop önce", "Belirsiz", "Kullanılamayan",
                       "50.0% (n=2)", "Gözlenen yolda hedef-önce oranı"):
            self.assertIn(needle, cards, needle)
        self.assertIn("ATR1_STOP_2R_TARGET_4H_V1", out["targetGeometry"])
        self.assertIn("240.0 dk", out["targetGeometry"])
        breakdown = out["targetBreakdown"]
        for label in ("Tümü", "Long", "Short", "FRESH", "EXTENDED", "MATURE"):
            self.assertIn(f"<b>{label}</b>", breakdown, label)
        rows = out["targetRows"]
        for needle in ("AAAUSDT", "1.0125", "1.0105", "1.0165",
                       "OBSERVED_TARGET_FIRST_AFTER_PREFIX", "OBSERVED_STOP_FIRST_AFTER_PREFIX",
                       "AMBIGUOUS_SAME_BAR", "OPEN", "ELIGIBLE", "MATURE", "kör ön 33 sn / arka 27 sn",
                       "5m: açık 0.3R", "4h: OBSERVED_TARGET_FIRST_AFTER_PREFIX 2R"):
            self.assertIn(needle, rows, needle)
        self.assertNotIn("1970", rows)                                             # null times never become epoch dates
        self.assertIn("Uygun OLMAYAN tetikler ayrı ölçülür", out["targetIneligible"])
        self.assertIn("işlem sinyali değildir", out["targetNotice"])
        self.assertIn("yapısal stopu değildir", out["targetNotice"])
        self.assertIn("transport:URLError×2", out["targetNotice"])
        self.assertIn("Hedef yolu DEGRADED", out["pageHealth"])

    def test_missing_data_renders_unavailable_not_fake_numbers(self) -> None:
        payload = dict(APP.cpc_explosion_target_payload(), available=False, reason="missing")
        out = self.render(payload)
        self.assertIn("Henüz dondurulmuş hedef hipotezi yok", out["targetRows"])
        self.assertIn("veri okunamadı: missing", out["targetNotice"])
        self.assertIn("- (örnek yok)", out["targetCards"])

    def test_fetch_failure_is_isolated_and_reported(self) -> None:
        out = self.render({"__fail": True})
        self.assertIn("Hedef yolu telemetrisi okunamadı", out["targetRows"])
        self.assertIn("Hedef yolu hata", out["pageHealth"])


if __name__ == "__main__":
    unittest.main()
