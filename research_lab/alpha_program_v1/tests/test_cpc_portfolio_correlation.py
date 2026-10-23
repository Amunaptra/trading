import copy
import math
import unittest

from research_lab.alpha_program_v1.cpc_feature_snapshot import HOUR
from research_lab.alpha_program_v1.cpc_portfolio_correlation import build_correlation_evidence


DECISION = 900 * HOUR - 1
AS_OF = DECISION + 100


def bars(symbol, changes, *, receipt_offset=1):
    price = 100.0
    closes = [price]
    for change in changes:
        price *= math.exp(change)
        closes.append(price)
    start = DECISION - (len(closes) - 1) * HOUR
    result = []
    for index, close in enumerate(closes):
        close_time = start + index * HOUR
        open_time = close_time - HOUR + 1
        result.append({
            "schema_version": "BinanceUsdmClosedKline1hV1",
            "symbol": symbol, "timeframe": "1h", "closed": True,
            "market_environment": "binance_usdm_public",
            "open_time": open_time, "close_time": close_time,
            "requested_at_ms": close_time + receipt_offset,
            "received_at_ms": close_time + receipt_offset + 1,
            "open": close, "high": close, "low": close, "close": close,
            "volume": 1, "quote_volume": 1, "trade_count": 1,
            "taker_buy_quote": 0.5, "source_ref": f"{symbol}:{close_time}",
        })
    return result


class CPCPortfolioCorrelationTests(unittest.TestCase):
    def test_complete_matrix_and_deterministic_identity(self):
        changes = [0.001 + (index % 7) * 0.0001 for index in range(720)]
        source = {"AUSDT": bars("AUSDT", changes),
                  "BUSDT": bars("BUSDT", changes),
                  "CUSDT": bars("CUSDT", [-value for value in changes])}
        before = copy.deepcopy(source)
        first = build_correlation_evidence(
            source, candidate_symbols=["CUSDT", "AUSDT", "BUSDT"],
            snapshot_id="snapshot", decision_time=DECISION, as_of_ms=AS_OF)
        second = build_correlation_evidence(
            source, candidate_symbols=["AUSDT", "BUSDT", "CUSDT"],
            snapshot_id="snapshot", decision_time=DECISION, as_of_ms=AS_OF)
        self.assertEqual(first, second)
        self.assertEqual(before, source)
        self.assertAlmostEqual(1.0, first["pairs"]["AUSDT|BUSDT"], places=12)
        self.assertAlmostEqual(-1.0, first["pairs"]["AUSDT|CUSDT"], places=12)

    def test_missing_history_and_future_receipt_fail_closed(self):
        changes = [0.001 + (index % 5) * 0.0001 for index in range(720)]
        source = {"AUSDT": bars("AUSDT", changes),
                  "BUSDT": bars("BUSDT", changes[:-1])}
        # A revision visible only after the snapshot cutoff cannot repair B.
        future = copy.deepcopy(source["AUSDT"][-1])
        future.update(symbol="BUSDT", source_ref="future", received_at_ms=AS_OF + 1,
                      requested_at_ms=AS_OF)
        source["BUSDT"].append(future)
        result = build_correlation_evidence(
            source, candidate_symbols=["AUSDT", "BUSDT"],
            snapshot_id="snapshot", decision_time=DECISION, as_of_ms=AS_OF)
        self.assertNotIn("AUSDT|BUSDT", result["pairs"])
        self.assertEqual("symbol_evidence_unavailable",
                         result["unavailable_pairs"]["AUSDT|BUSDT"])

    def test_input_validation_rejects_duplicates(self):
        with self.assertRaisesRegex(ValueError, "invalid_correlation_request"):
            build_correlation_evidence(
                {}, candidate_symbols=["AUSDT", "AUSDT"], snapshot_id="snapshot",
                decision_time=DECISION, as_of_ms=AS_OF)


if __name__ == "__main__":
    unittest.main()
