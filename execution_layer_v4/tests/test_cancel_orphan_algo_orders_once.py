import unittest

from execution_layer_v4.cancel_orphan_algo_orders_once import is_owned_protection


class CancelOrphanOwnershipTests(unittest.TestCase):
    def test_v4_and_cpc_protection_prefixes_are_owned(self):
        self.assertTrue(is_owned_protection("v4stop_example"))
        self.assertTrue(is_owned_protection("cpcsl_example"))
        self.assertTrue(is_owned_protection("cpctp_example"))

    def test_unrelated_algo_is_not_owned(self):
        self.assertFalse(is_owned_protection("manual_order"))


if __name__ == "__main__":
    unittest.main()
