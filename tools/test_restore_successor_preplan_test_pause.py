import unittest
from tools.restore_successor_preplan_test_pause import validate_preplan, validate_empty


class RecoverySafety(unittest.TestCase):
    def setUp(self):
        self.original = dict(mode='ACTIVE_DEMO', orders_enabled=True, other='preserved')
        self.proof = dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',
            status='BATCH_FAILED_ENTRIES_PAUSED', before_boundary=[], cleanup=[],
            capacity_target=10, symbols=[str(i) for i in range(10)])

    def test_exact_preplan_allowed(self):
        validate_preplan(self.proof, self.original, dict(self.original, orders_enabled=False))

    def test_any_activity_or_drift_rejected(self):
        for change in (dict(plans=[{}]), dict(attempts=[{}]), dict(cleanup=[{}]),
                       dict(before_boundary=[{}]), dict(status='BATCH_STARTED')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_preplan(dict(self.proof, **change), self.original,
                                 dict(self.original, orders_enabled=False))
        with self.assertRaises(ValueError):
            validate_preplan(self.proof, self.original, dict(self.original, orders_enabled=False, other='drift'))

    def test_fresh_flat_empty_allowed(self):
        validate_empty(dict(positions=[dict(positionAmt='0')]), [], [], [])

    def test_nonflat_orders_owner_and_missing_rejected(self):
        for values in ((dict(positions=[dict(positionAmt='1')]), [], [], []),
                       (dict(positions=[]), [{}], [], []),
                       (dict(positions=[]), [], [{}], []),
                       (dict(positions=[]), [], [], [{}]), ({}, [], [], []),
                       (dict(positions=[]), None, [], [])):
            with self.subTest(values=values), self.assertRaises(ValueError):
                validate_empty(*values)


if __name__ == '__main__':
    unittest.main()
