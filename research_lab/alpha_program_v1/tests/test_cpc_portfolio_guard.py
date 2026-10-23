import unittest

from research_lab.alpha_program_v1.cpc_portfolio_guard import evaluate_portfolio_guard


def owner(symbol="AUSDT", side="long"):
    return {"symbol": symbol, "side": side, "reservation_reference": f"reserve-{symbol}",
            "protection_client_ids": [f"sl-{symbol}", f"tp-{symbol}"]}


def arguments():
    return {
        "intent_id": "intent", "observed_at_ms": 100,
        "exchange_positions": [{"symbol": "AUSDT", "positionAmt": "2"}],
        "exchange_orders": [],
        "exchange_algos": [
            {"symbol": "AUSDT", "clientAlgoId": "sl-AUSDT"},
            {"symbol": "AUSDT", "clientAlgoId": "tp-AUSDT"}],
        "account": {"multiAssetsMargin": False},
        "position_mode": {"dualSidePosition": False},
        "owned_positions": [owner()],
    }


class CPCPortfolioGuardTests(unittest.TestCase):
    def test_exact_owned_protected_portfolio_is_allowed(self):
        result = evaluate_portfolio_guard(**arguments())
        self.assertEqual("ALLOWED", result["status"])
        self.assertEqual(1, result["owned_position_count"])

    def test_flat_account_is_allowed_with_empty_ownership(self):
        args = arguments()
        args.update(exchange_positions=[], exchange_algos=[], owned_positions=[])
        self.assertEqual("ALLOWED", evaluate_portfolio_guard(**args)["status"])

    def test_foreign_position_and_algo_fail_closed(self):
        args = arguments()
        args["exchange_positions"].append({"symbol": "XUSDT", "positionAmt": "-1"})
        args["exchange_algos"].append({"symbol": "XUSDT", "clientAlgoId": "foreign"})
        result = evaluate_portfolio_guard(**args)
        self.assertIn("foreign_or_unowned_position", result["reasons"])
        self.assertIn("foreign_or_mismatched_algo_order", result["reasons"])

    def test_exact_v4_profit_lock_stop_for_owned_position_is_allowed(self):
        args = arguments()
        args["exchange_algos"].append({
            "symbol": "AUSDT", "clientAlgoId": "v4pl_exact-managed-stop",
            "orderType": "STOP_MARKET", "side": "SELL", "positionSide": "BOTH",
            "algoStatus": "NEW", "quantity": "2", "reduceOnly": True,
        })
        result = evaluate_portfolio_guard(**args)
        self.assertEqual("ALLOWED", result["status"])
        self.assertEqual(1, result["managed_auxiliary_stop_count"])

    def test_v4_profit_lock_prefix_does_not_bypass_exact_stop_contract(self):
        mutations = (
            {"quantity": "1"}, {"side": "BUY"}, {"reduceOnly": False},
            {"orderType": "TAKE_PROFIT_MARKET"}, {"algoStatus": "CANCELED"},
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                args = arguments()
                order = {
                    "symbol": "AUSDT", "clientAlgoId": "v4pl_not-exact",
                    "orderType": "STOP_MARKET", "side": "SELL",
                    "positionSide": "BOTH", "algoStatus": "NEW",
                    "quantity": "2", "reduceOnly": True,
                }
                order.update(mutation)
                args["exchange_algos"].append(order)
                result = evaluate_portfolio_guard(**args)
                self.assertIn("foreign_or_mismatched_algo_order", result["reasons"])

    def test_missing_protection_side_mismatch_and_standard_order_reject(self):
        args = arguments()
        args["exchange_positions"][0]["positionAmt"] = "-2"
        args["exchange_algos"].pop()
        args["exchange_orders"] = [{"symbol": "AUSDT", "clientOrderId": "entry"}]
        result = evaluate_portfolio_guard(**args)
        self.assertIn("owned_position_side_mismatch", result["reasons"])
        self.assertIn("owned_position_protection_missing", result["reasons"])
        self.assertIn("account_has_open_standard_order", result["reasons"])

    def test_ownership_claim_without_exchange_position_rejects(self):
        args = arguments()
        args.update(exchange_positions=[], exchange_algos=[])
        self.assertIn("owned_position_missing_on_exchange",
                      evaluate_portfolio_guard(**args)["reasons"])


if __name__ == "__main__":
    unittest.main()
