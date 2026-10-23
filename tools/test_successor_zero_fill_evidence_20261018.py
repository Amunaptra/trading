import copy
import unittest
from tools.prove_successor_zero_fill_evidence_20261018 import inputs,prove,CID


class ZeroFillEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c,m,_=inputs();cls.original=next(r for r in c['owners'] if r['candidate']==CID)
        cls.event=m['event'];cls.observed=c['observed_at_ms']

    def setUp(self):
        self.item=copy.deepcopy(self.original);self.reply=copy.deepcopy(self.event)

    def check(self):return prove(self.item,self.reply,self.observed)

    def test_exact_zero_is_attempt_not_trade_or_zero_pnl(self):
        r=self.check()
        self.assertFalse(r['actual_entry_confirmed'])
        self.assertTrue(r['retained_in_attempt_denominator'])
        self.assertIsNone(r['trade_cash']);self.assertIsNone(r['trade_outcome'])
        self.assertFalse(r['original_reader_or_ledger_rewritten'])

    def test_partial_fill_never_zero(self):
        self.reply['response_data']['executedQty']='0.1'
        with self.assertRaises(ValueError):self.check()

    def test_negative_fill_never_zero(self):
        self.reply['response_data']['executedQty']='-1'
        with self.assertRaises(ValueError):self.check()

    def test_wrong_client_refused(self):
        self.reply['response_data']['clientOrderId']='other'
        with self.assertRaises(ValueError):self.check()

    def test_new_ack_not_terminal_proof(self):
        self.reply['response_data']['status']='NEW'
        with self.assertRaises(ValueError):self.check()

    def test_state_label_alone_insufficient(self):
        self.reply.pop('response_data')
        with self.assertRaises((KeyError,ValueError)):self.check()

    def test_order_clock_before_claim_refused(self):
        self.reply['response_data']['updateTime']=self.item['owner']['submitted_at_ms']-1
        with self.assertRaises(ValueError):self.check()

    def test_positive_entry_contradiction_refused(self):
        self.item['owner']['entry_order']={'executedQty':'1'}
        with self.assertRaises(ValueError):self.check()

    def test_unreleased_unknown_not_reclassified(self):
        self.item['state']='OUTCOME_UNKNOWN'
        with self.assertRaises(ValueError):self.check()


if __name__=='__main__':unittest.main()
