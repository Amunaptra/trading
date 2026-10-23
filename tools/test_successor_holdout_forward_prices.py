import unittest
from tools.extract_successor_holdout_forward_prices import choose_forward,FIVE


class ForwardReceiptTests(unittest.TestCase):
    def bar(self,received,close=100):return dict(open=100,high=102,low=99,close=close,received_at_ms=received)

    def test_late_history_cannot_fake_early_confirmation(self):
        self.assertEqual(choose_forward([self.bar(2*FIVE)],FIVE),(None,False))

    def test_actual_earliest_receipt_and_conflict(self):
        early=self.bar(FIVE+1);late=self.bar(FIVE+10,101)
        chosen,conflict=choose_forward([late,early],FIVE)
        self.assertEqual(chosen,early);self.assertTrue(conflict)

    def test_identical_price_not_conflict(self):
        chosen,conflict=choose_forward([self.bar(FIVE+10),self.bar(FIVE+1)],FIVE)
        self.assertEqual(chosen['received_at_ms'],FIVE+1);self.assertFalse(conflict)


if __name__=='__main__':unittest.main()
