import json
import tempfile
import time
import unittest
from decimal import Decimal
from pathlib import Path

from execution_layer_v4.cpc_portfolio_runtime_once import (
    _capture_portfolio_final_evidence, _filter_demo_execution_pool,
    _preserve_last_batch,
    run_cpc_portfolio_cycle,
)
from research_lab.alpha_program_v1.cpc_portfolio_decision import decide_candidate_pool
from research_lab.alpha_program_v1.cpc_acceptance import ReservationLedger
from research_lab.alpha_program_v1.cpc_portfolio_guard import evaluate_portfolio_guard
from research_lab.alpha_program_v1.cpc_v4_gateway import DemoSymbolUnavailableError
from research_lab.alpha_program_v1.tests.test_cpc_demo_decision import TIME, eligible, fixture
from research_lab.alpha_program_v1.tests.test_cpc_queue import inputs


class PortfolioRuntimeStatusHistoryTest(unittest.TestCase):
    def test_completed_batch_survives_later_stale_cycle(self):
        completed = _preserve_last_batch({
            "status": "BATCH_COMPLETED", "snapshot_id": "snap-1",
            "allocation_plan": {"allocation_plan_id": "allocation-1"},
            "results": [{"symbol": "PROVEUSDT", "status": "REJECTED",
                         "reason": "marketable_price_outside_desired_entry_zone"}],
            "halt_reason": None,
        }, None, recorded_at_ms=1000)
        stale = _preserve_last_batch({
            "status": "STALE_POOL", "reason": "entry_window_expired",
            "results": [],
        }, completed, recorded_at_ms=2000)

        self.assertEqual(2000, stale["updated_at_ms"])
        self.assertEqual(1000, stale["last_batch"]["recorded_at_ms"])
        self.assertEqual("REJECTED", stale["last_batch"]["results"][0]["status"])

    def test_new_completed_batch_replaces_previous_batch(self):
        previous = {"last_batch": {"recorded_at_ms": 1000, "snapshot_id": "old"}}
        current = _preserve_last_batch({
            "status": "BATCH_COMPLETED", "snapshot_id": "new",
            "allocation_plan": {"allocation_plan_id": "allocation-new"},
            "results": [{"symbol": "NEWUSDT", "status": "REJECTED"}],
            "halt_reason": None,
        }, previous, recorded_at_ms=3000)

        self.assertEqual("new", current["last_batch"]["snapshot_id"])
        self.assertEqual(3000, current["last_batch"]["recorded_at_ms"])

    def test_stale_candidate_retry_does_not_erase_meaningful_batch(self):
        previous = {"last_batch": {
            "recorded_at_ms": 1000, "snapshot_id": "meaningful",
            "results": [{"symbol": "PROVEUSDT", "status": "REJECTED",
                         "reason": "marketable_price_outside_desired_entry_zone"}],
        }}
        current = _preserve_last_batch({
            "status": "BATCH_COMPLETED", "snapshot_id": "retry",
            "allocation_plan": {"allocation_plan_id": "allocation-retry"},
            "results": [{"symbol": "PROVEUSDT", "status": "STALE_CANDIDATE"}],
            "halt_reason": None,
        }, previous, recorded_at_ms=4000)

        self.assertEqual("meaningful", current["last_batch"]["snapshot_id"])
        self.assertEqual(
            "marketable_price_outside_desired_entry_zone",
            current["last_batch"]["results"][0]["reason"],
        )


class DemoExecutionUniverseFilterTest(unittest.TestCase):
    def test_invalid_demo_symbol_is_removed_before_allocation(self):
        pool = {"candidates": [
            {"candidate_id": "valid", "pool_rank": 1, "symbol": "LITUSDT", "side": "long"},
            {"candidate_id": "invalid", "pool_rank": 2, "symbol": "GENIUSUSDT", "side": "long"},
        ]}
        filtered, rejected = _filter_demo_execution_pool(
            PortfolioGateway(unavailable_demo_symbols={"GENIUSUSDT"}),
            pool, max_workers=2)

        self.assertEqual(["LITUSDT"], [row["symbol"] for row in filtered["candidates"]])
        self.assertEqual("GENIUSUSDT", rejected[0]["symbol"])
        self.assertEqual("execution_universe", rejected[0]["stage"])
        self.assertEqual("not_listed_in_demo_execution_universe", rejected[0]["reason"])

    def test_transient_rules_failure_is_not_misclassified_as_incompatible(self):
        class BrokenGateway(PortfolioGateway):
            def capture_symbol_rules(self, symbol):
                raise RuntimeError("demo_exchange_info_read_failed")

        with self.assertRaisesRegex(RuntimeError, "demo_exchange_info_read_failed"):
            _filter_demo_execution_pool(
                BrokenGateway(),
                {"candidates": [{"candidate_id": "x", "pool_rank": 1,
                                  "symbol": "LITUSDT", "side": "long"}]},
                max_workers=1)


class PortfolioGateway:
    def __init__(self, *, fail_evidence_symbol=None, unavailable_demo_symbols=()):
        self.positions = {}
        self.algos = {}
        self.orders = {}
        self.submit_calls = []
        self.commission_refresh_calls = []
        self.execution_refresh_order = []
        self.fail_evidence_symbol = fail_evidence_symbol
        self.unavailable_demo_symbols = set(unavailable_demo_symbols)

    def capture_symbol_rules(self, symbol):
        if symbol in self.unavailable_demo_symbols:
            raise DemoSymbolUnavailableError(
                "not_listed_in_demo_execution_universe")
        return {"symbol": symbol, "tick_size": "0.01", "step_size": "0.001",
                "min_qty": "0.001", "max_qty": "100", "min_notional": "1"}

    def capture_candidate_evidence(self, symbol):
        if symbol == self.fail_evidence_symbol:
            raise RuntimeError("forced_evidence_failure")
        return {
            "quote": {"ok": True, "symbol": symbol, "execution_environment": "binance_futures_demo",
                      "public_environment": "binance_usdm_public", "public_price": "100",
                      "best_bid": "100", "best_ask": "100",
                      "public_observed_at_ms": TIME + 1_000,
                      "demo_observed_at_ms": TIME + 1_000,
                      "observed_at_ms": TIME + 1_000},
            "commission": {"symbol": symbol,
                           "execution_environment": "binance_futures_demo",
                           "taker_rate": "0.0004", "source_ref": f"fee:{symbol}",
                           "observed_at_ms": TIME + 1_000},
            "rules": {"symbol": symbol, "tick_size": "0.01", "step_size": "0.001",
                      "min_qty": "0.001", "max_qty": "100", "min_notional": "1"},
        }

    def capture_execution_quote(self, symbol):
        self.execution_refresh_order.append(("quote", symbol))
        return {"ok": True, "symbol": symbol, "execution_environment": "binance_futures_demo",
                "public_environment": "binance_usdm_public", "public_price": "100",
                "best_bid": "100", "best_ask": "100",
                "public_observed_at_ms": TIME + 1_000,
                "demo_observed_at_ms": TIME + 1_000,
                "observed_at_ms": TIME + 1_000}

    def capture_execution_commission(self, symbol):
        self.commission_refresh_calls.append(symbol)
        self.execution_refresh_order.append(("commission", symbol))
        return {"symbol": symbol, "execution_environment": "binance_futures_demo",
                "taker_rate": "0.0004", "source_ref": f"fresh-fee:{symbol}",
                "observed_at_ms": TIME + 1_000}

    def portfolio_guard(self, *, intent_id, owned_positions, observed_at_ms=None):
        return evaluate_portfolio_guard(
            intent_id=intent_id, observed_at_ms=observed_at_ms or TIME + 1_000,
            exchange_positions=[{"symbol": symbol, "positionAmt": amount}
                                for symbol, amount in self.positions.items()],
            exchange_orders=[], exchange_algos=list(self.algos.values()),
            account={"multiAssetsMargin": False},
            position_mode={"dualSidePosition": False},
            owned_positions=owned_positions)

    def lookup_order_by_client_id(self, symbol, client_order_id):
        row = self.orders.get(client_order_id)
        return {"status": "FOUND" if row else "NOT_FOUND", "symbol": symbol,
                "client_order_id": client_order_id, "order": row}

    def prepare_symbol_settings(self, **kwargs):
        return {"status": "VERIFIED", **kwargs}

    def submit_entry(self, request):
        self.submit_calls.append(dict(request))
        symbol = request["symbol"]
        if request.get("reduceOnly") is True:
            self.positions.pop(symbol, None)
        else:
            amount = Decimal(request["quantity"])
            self.positions[symbol] = str(amount if request["side"] == "BUY" else -amount)
        row = {"status": "FILLED", "origQty": request["quantity"],
               "executedQty": request["quantity"],
               "clientOrderId": request["newClientOrderId"]}
        self.orders[request["newClientOrderId"]] = row
        return {"ok": True, "data": row}

    def open_position(self, symbol):
        amount = self.positions.get(symbol)
        return None if amount is None else {"symbol": symbol, "positionAmt": amount,
                                             "entryPrice": "100"}

    def mark_price(self, symbol):
        return "100"

    def lookup_protection_by_client_id(self, symbol, client_order_id):
        row = self.algos.get(client_order_id)
        return {"status": "FOUND" if row else "NOT_FOUND", "symbol": symbol,
                "client_order_id": client_order_id, "order": row}

    def submit_protection(self, request):
        client_id = request["newClientOrderId"]
        self.algos[client_id] = {"symbol": request["symbol"],
                                 "clientAlgoId": client_id, "status": "NEW"}
        return {"ok": True, "data": self.algos[client_id]}


class StaleBatchQuoteGateway(PortfolioGateway):
    def capture_candidate_evidence(self, symbol):
        evidence = super().capture_candidate_evidence(symbol)
        evidence["quote"] = {**evidence["quote"],
                             "public_observed_at_ms": TIME - 5_000,
                             "demo_observed_at_ms": TIME - 5_000,
                             "observed_at_ms": TIME - 5_000}
        evidence["commission"] = {**evidence["commission"],
                                  "observed_at_ms": TIME - 90_000_000}
        return evidence


class SkewedFinalEvidenceGateway:
    def __init__(self):
        self.calls = []

    def portfolio_guard(self, *, intent_id, owned_positions):
        self.calls.append("guard")
        time.sleep(0.04)
        return {"status": "ALLOWED", "intent_id": intent_id,
                "observed_at_ms": time.time_ns() // 1_000_000}

    def capture_execution_quote(self, symbol):
        self.calls.append("quote")
        return {"symbol": symbol, "observed_at_ms": time.time_ns() // 1_000_000}


def setup(root, count=2):
    seed = inputs(root / "seed.sqlite3")
    snapshot = fixture()
    snapshot.update(decision_time=TIME, runtime_authority="NONE")
    for index in range(count):
        eligible(snapshot["rows"][index], 0.9 - index * 0.05)["close"] = 100.0
    pool = decide_candidate_pool(snapshot, decision_time=TIME, last_selected={})
    symbols = [row["symbol"] for row in pool["candidates"]]
    pairs = {"|".join(sorted((left, right))): 0.1
             for index, left in enumerate(symbols) for right in symbols[index + 1:]}
    correlations = {"schema_version": "CPCPortfolioCorrelationEvidenceV1",
                    "snapshot_id": snapshot["snapshot_id"], "decision_time": TIME,
                    "as_of_ms": TIME, "lookback_hours": 720, "evidence_id": "corr",
                    "pairs": pairs, "unavailable_pairs": {}, "unavailable_symbols": {}}
    runtime = root / "research_lab" / "runtime"
    runtime.mkdir(parents=True)
    for name, value in (("cpc_feature_snapshot.json", snapshot),
                        ("cpc_portfolio_candidate_pool.json", pool),
                        ("cpc_portfolio_correlations.json", correlations)):
        (runtime / name).write_text(json.dumps(value), encoding="utf-8")
    policy = {**seed["approved_policy"],
              "schema_version": "CPCPortfolioRiskApprovalCardV2",
              "approval_status": "APPROVED", "automatic_execution_enabled": True,
              "target_risk_usdt": "1.5", "total_risk_usdt": "9", "max_positions": 8,
              "max_direction_risk_usdt": "6",
              "max_correlation_cluster_positions": 2,
              "max_correlation_cluster_risk_usdt": "3",
              "correlation_threshold_abs": 0.8,
              "max_final_guard_age_ms": 2_000, "candidate_evidence_workers": 4}
    settings = {"environment": "binance_futures_demo", "order_submit_enabled": True}
    return settings, policy, pool


class CPCPortfolioRuntimeTests(unittest.TestCase):
    def test_watching_entry_gate_does_not_reserve_or_submit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root, count=1)
            class LateQuoteGateway(PortfolioGateway):
                def capture_execution_quote(self, symbol):
                    value = super().capture_execution_quote(symbol)
                    return {**value, "public_price": "101", "best_bid": "101",
                            "best_ask": "101"}

            gateway = LateQuoteGateway()
            entry_quality_policy = {
                "schema_version": "CPCEntryQualityPolicyV1",
                "approval_status": "APPROVED", "enabled": True,
                "continuation_entry": {
                    "enabled": True, "confirmation_timeframe": "5m",
                    "max_early_extension_r": "0.25",
                    "original_invalidation_r": "1",
                    "max_resume_extension_r": "0.25",
                },
            }

            result = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                entry_quality_policy=entry_quality_policy,
                gateway=gateway, now=lambda: TIME + 1_000)

            self.assertEqual("BATCH_COMPLETED", result["status"])
            self.assertEqual("WATCHING_RETEST", result["results"][0]["status"])
            self.assertEqual([], gateway.submit_calls)
            self.assertEqual({}, gateway.positions)
            ledger = ReservationLedger(root / "research_lab/runtime/cpc_runtime.sqlite3")
            self.assertEqual([], ledger.active_reservations())

    def test_early_route_executes_and_is_persisted_in_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, pool = setup(root, count=1)
            entry_quality_policy = {
                "schema_version": "CPCEntryQualityPolicyV1",
                "approval_status": "APPROVED", "enabled": True,
                "continuation_entry": {
                    "enabled": True, "confirmation_timeframe": "5m",
                    "max_early_extension_r": "0.25",
                    "original_invalidation_r": "1",
                    "max_resume_extension_r": "0.25",
                },
            }
            gateway = PortfolioGateway()

            result = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                entry_quality_policy=entry_quality_policy,
                gateway=gateway, now=lambda: TIME + 1_000)

            self.assertEqual("PROTECTED_OPEN", result["results"][0]["status"])
            candidate_id = pool["candidates"][0]["candidate_id"]
            artifact = json.loads((root / "research_lab/runtime/cpc_artifacts"
                                   / f"{candidate_id}.json").read_text())
            self.assertEqual("EARLY_CONTINUATION",
                             artifact["entry_quality_gate"]["route"])

    def test_late_published_pool_is_not_stale_inside_signal_window(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root)
            policy.update(signal_validity_seconds=3600, entry_attempt_ttl_seconds=240)
            result = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=PortfolioGateway(), now=lambda: TIME + 1_200_000)
            self.assertNotEqual("STALE_POOL", result["status"])
            self.assertNotEqual("signal_window_expired", result.get("reason"))

    def test_final_evidence_reads_slow_guard_before_short_lived_quote(self):
        now = lambda: time.time_ns() // 1_000_000
        gateway = SkewedFinalEvidenceGateway()
        guard, quote, timing = _capture_portfolio_final_evidence(
            gateway=gateway, intent_id="intent", symbol="BTCUSDT",
            owned_positions=[], now=now, max_quote_age_ms=15,
            max_guard_age_ms=15, attempts=5, max_alignment_delay_ms=100)
        self.assertEqual("ALLOWED", guard["status"])
        self.assertLessEqual(timing["quote_age_ms"], 15)
        self.assertLessEqual(timing["guard_age_ms"], 15)
        self.assertEqual(1, timing["attempt"])
        self.assertEqual(["guard", "quote"], gateway.calls)

    def test_disabled_policy_performs_no_gateway_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root)
            policy["automatic_execution_enabled"] = False
            result = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=object(), now=lambda: TIME + 1_000)
            self.assertEqual("DISABLED", result["status"])

    def test_empty_strategy_pool_is_wait_not_allocation_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root)
            runtime = root / "research_lab" / "runtime"
            snapshot = fixture()
            snapshot.update(decision_time=TIME, runtime_authority="NONE")
            pool = decide_candidate_pool(
                snapshot, decision_time=TIME, last_selected={})
            correlations = {
                "schema_version": "CPCPortfolioCorrelationEvidenceV1",
                "snapshot_id": snapshot["snapshot_id"],
                "decision_time": TIME, "as_of_ms": TIME,
                "lookback_hours": 720, "evidence_id": "corr-empty",
                "pairs": {}, "unavailable_pairs": {},
                "unavailable_symbols": {},
            }
            for name, value in (
                ("cpc_feature_snapshot.json", snapshot),
                ("cpc_portfolio_candidate_pool.json", pool),
                ("cpc_portfolio_correlations.json", correlations),
            ):
                (runtime / name).write_text(json.dumps(value), encoding="utf-8")

            result = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=PortfolioGateway(), now=lambda: TIME + 1_000)

            self.assertEqual("WAIT", result["status"])
            self.assertEqual("no_eligible_candidate", result["reason"])

    def test_two_candidates_fill_and_receive_independent_protection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, pool = setup(root)
            gateway = PortfolioGateway()
            result = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 1_000)
            self.assertEqual("BATCH_COMPLETED", result["status"])
            self.assertEqual(["PROTECTED_OPEN", "PROTECTED_OPEN"],
                             [row["status"] for row in result["results"]])
            self.assertEqual(2, len(gateway.positions))
            self.assertEqual(4, len(gateway.algos))
            self.assertEqual(2, len(gateway.submit_calls))
            self.assertEqual([], gateway.commission_refresh_calls)
            for candidate in pool["candidates"]:
                artifact = root / "research_lab/runtime/cpc_artifacts" / f"{candidate['candidate_id']}.json"
                self.assertTrue(artifact.exists())
                self.assertIn("protection_plan", json.loads(artifact.read_text()))
            context = json.loads((root / "research_lab/runtime/cpc_portfolio_correlation_context.json").read_text())
            self.assertEqual(sorted(gateway.positions), context["symbols"])

    def test_one_evidence_failure_does_not_drop_other_ready_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, pool = setup(root)
            failed_symbol = pool["candidates"][0]["symbol"]
            gateway = PortfolioGateway(fail_evidence_symbol=failed_symbol)
            result = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 1_000)
            self.assertEqual("BATCH_COMPLETED", result["status"])
            self.assertEqual(1, len(gateway.positions))
            self.assertEqual("candidate_evidence", result["results"][0]["stage"])
            self.assertEqual("PROTECTED_OPEN", result["results"][1]["status"])

    def test_stale_parallel_batch_quote_and_commission_are_refreshed_before_each_intent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root)
            gateway = StaleBatchQuoteGateway()
            result = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 1_000)
            self.assertEqual("BATCH_COMPLETED", result["status"])
            self.assertEqual(["PROTECTED_OPEN", "PROTECTED_OPEN"],
                             [row["status"] for row in result["results"]])
            self.assertEqual(2, len(gateway.commission_refresh_calls))
            self.assertEqual("commission", gateway.execution_refresh_order[0][0])
            self.assertEqual("quote", gateway.execution_refresh_order[1][0])

    def test_durable_cooldown_removes_previously_accepted_symbols(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root)
            gateway = PortfolioGateway()
            first = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 1_000)
            self.assertEqual("BATCH_COMPLETED", first["status"])
            ledger = ReservationLedger(root / "research_lab/runtime/cpc_runtime.sqlite3")
            gateway.positions.clear(); gateway.algos.clear()
            for row in ledger.active_reservations():
                ledger.transition(
                    reference=row["reference"], draft_id=row["draft_id"],
                    candidate_id=row["candidate_id"], to_state="RELEASED",
                    at_ms=TIME + 2_000,
                    reconciliation={"status": "SUCCESS", "reference": "test-flat",
                                    "observed_at_ms": TIME + 2_000,
                                    "candidate_id": row["candidate_id"],
                                    "has_open_exposure": False})
            second = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 2_000)
            self.assertEqual("WAIT", second["status"])
            self.assertEqual("no_eligible_candidate", second["reason"])

    def test_restart_reverifies_existing_protection_without_resubmit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root)
            gateway = PortfolioGateway()
            first = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 1_000)
            self.assertEqual("BATCH_COMPLETED", first["status"])
            submitted = len(gateway.submit_calls)
            second = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 2_000)
            self.assertEqual("WAIT", second["status"])
            self.assertEqual(2, sum(row.get("status") == "RECOVERED_PROTECTED"
                                    for row in second["recovery"]))
            self.assertEqual(submitted, len(gateway.submit_calls))

    def test_unknown_fill_is_reconciled_protected_and_reopened_without_resubmit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root, count=1)
            gateway = PortfolioGateway()
            first = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 1_000)
            self.assertEqual("BATCH_COMPLETED", first["status"])
            ledger = ReservationLedger(root / "research_lab/runtime/cpc_runtime.sqlite3")
            row = ledger.active_reservations()[0]
            ledger.transition(reference=row["reference"], draft_id=row["draft_id"],
                              candidate_id=row["candidate_id"], to_state="UNKNOWN",
                              at_ms=TIME + 2_000)
            submitted = len(gateway.submit_calls)

            recovered = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 3_000)

            self.assertEqual("WAIT", recovered["status"])
            self.assertEqual(submitted, len(gateway.submit_calls))
            self.assertEqual("OPEN", ledger.active_reservations()[0]["state"])
            self.assertTrue(any(row.get("status") == "RECOVERED_PROTECTED"
                                for row in recovered["recovery"]))

    def test_unknown_not_found_releases_after_portfolio_guard_without_resubmit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, policy, _ = setup(root, count=1)
            gateway = PortfolioGateway()
            first = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 1_000)
            self.assertEqual("BATCH_COMPLETED", first["status"])
            ledger = ReservationLedger(root / "research_lab/runtime/cpc_runtime.sqlite3")
            row = ledger.active_reservations()[0]
            ledger.transition(reference=row["reference"], draft_id=row["draft_id"],
                              candidate_id=row["candidate_id"], to_state="UNKNOWN",
                              at_ms=TIME + 2_000)
            gateway.positions.clear(); gateway.algos.clear(); gateway.orders.clear()
            submitted = len(gateway.submit_calls)

            recovered = run_cpc_portfolio_cycle(
                root=root, settings=settings, policy=policy,
                gateway=gateway, now=lambda: TIME + 3_000)

            self.assertEqual("WAIT", recovered["status"])
            self.assertEqual(submitted, len(gateway.submit_calls))
            self.assertEqual([], ledger.active_reservations())
            self.assertTrue(any(row.get("status") == "RECOVERED_RELEASED"
                                for row in recovered["recovery"]))


if __name__ == "__main__":
    unittest.main()
