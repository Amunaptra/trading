import unittest
from tools.freeze_successor_new_closures import baseline_identity


class BaselineIdentityTests(unittest.TestCase):
    def test_normalized(self):
        self.assertEqual(baseline_identity({'candidate':'a'}),'a')

    def test_canonical(self):
        self.assertEqual(baseline_identity({'successor_candidate_id':'b'}),'b')

    def test_both_equal(self):
        self.assertEqual(baseline_identity({'candidate':'a','successor_candidate_id':'a'}),'a')

    def test_conflicting(self):
        with self.assertRaisesRegex(ValueError,'conflict'):
            baseline_identity({'candidate':'a','successor_candidate_id':'b'})

    def test_missing(self):
        for row in ({},{'candidate':None},{'candidate':123}):
            with self.assertRaisesRegex(ValueError,'missing'):
                baseline_identity(row)


if __name__=='__main__':
    unittest.main()
