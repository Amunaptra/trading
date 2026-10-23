"""Cold frozen-capture tests; no network or production writes."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
from tools.decompose_retained_terminal_cash_20261018 import START, analyze


class RetainedTerminalCashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw=Path('data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1800_v1.json').read_bytes()
        pin=json.loads(Path('tools/retained_terminal_cash_input_20261018.json').read_text())['sha256']
        assert hashlib.sha256(raw).hexdigest()==pin
        cls.frozen=json.loads(raw)

    def setUp(self):
        self.capture=copy.deepcopy(self.frozen)

    def item(self):
        return next(r for r in self.capture['owners'] if r['owner']['symbol']=='ZEREBROUSDT'
                    and r['state']=='CLOSED' and r['owner']['entry_order']['time']>=START)

    def terminal(self):
        return next(o for o in self.item()['owner']['exit_algo_observations']['observations']
                    if int(o['response'].get('actualOrderId') or 0))

    def test_exact_cash_and_winners_preserved(self):
        result=analyze(self.capture)
        self.assertEqual(result['actual_entries'],7)
        self.assertEqual(result['stops']['closed_count'],3)
        self.assertEqual(result['other_closes']['closed_count'],3)
        self.assertEqual(result['all_closed']['net_excluding_funding'],'-3.18898978')
        self.assertEqual(result['stops']['net_excluding_funding'],'-6.10014899')
        self.assertEqual(result['other_closes']['net_excluding_funding'],'2.91115921')

    def test_reset_unknown_not_zero(self):
        result=analyze(self.capture)
        self.assertIsNone(result['whole_entry_cohort_net'])
        self.assertEqual(len(result['unknown']),1)
        self.assertEqual(result['unknown'][0]['state'],'ACCOUNT_RESET_UNRESOLVED')
        self.assertIsNone(result['unknown'][0]['cash'])

    def test_old_whitelist_not_fabricated(self):
        result=analyze(self.capture)
        old=next(r for r in result['closed'] if r['symbol']=='STRKUSDT')
        self.assertFalse(old['terminal'][0]['full_actual_price_saved'])

    def test_wrong_owner_refused(self):
        self.item()['owner']['exit_algo_observations']['candidate_id']='another-owner'
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_changed_trigger_refused(self):
        self.terminal()['response']['triggerPrice']='0.03'
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_changed_actual_price_refused(self):
        self.terminal()['response']['actualPrice']='0.03'
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_impossible_clock_refused(self):
        self.terminal()['response']['triggerTime']=self.terminal()['received_at_ms']+1
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_missing_terminal_refused(self):
        self.item()['owner']['exit_algo_observations']['observations']=[]
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_duplicate_owner_refused(self):
        self.capture['owners'].append(copy.deepcopy(self.item()))
        with self.assertRaises(ValueError):analyze(self.capture)

    def test_recorded_audit_failure_not_hidden(self):
        self.item()['owner']['exit_algo_observation_error']='missing evidence'
        with self.assertRaises(ValueError):analyze(self.capture)


if __name__=='__main__':unittest.main()
