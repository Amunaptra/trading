"""Supervisor regressions: integer contract fields must not silently truncate."""
import unittest

from execution_layer_v4.tests.test_cpc_source_contract import MODULE, make_source_plan


class CpcIntegerContractTests(unittest.TestCase):
    def test_invalid_integer_fields_reject_without_exception(self):
        for field in ("target_count", "leverage", "expires_at_ms"):
            for value in (True, 1.5, float("inf"), float("nan")):
                with self.subTest(field=field, value=value):
                    self.assertFalse(MODULE.matches_cpc_v4_source_plan(make_source_plan(**{field: value})))

    def test_sizing_must_not_truncate_leverage(self):
        for value in (1.5, float("inf"), float("nan")):
            with self.subTest(value=value):
                sizing, reasons = MODULE.cpc_v4_approved_sizing(make_source_plan(leverage=value))
                self.assertIsNone(sizing)
                self.assertIn("cpc_sizing_missing_or_invalid_leverage", reasons)
