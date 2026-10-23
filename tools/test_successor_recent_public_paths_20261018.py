import copy
import hashlib
import json
import os
from pathlib import Path
import unittest
from tools.analyze_successor_post_clock_public_paths_20261017 import analyze

PACK=Path(os.environ.get('SUCCESSOR_RECENT_PACKET',Path(__file__).resolve().parents[1]/'data_lake/research/successor_recent_public_paths_20261018_v1'))


class RecentPublicPathTests(unittest.TestCase):
    def setUp(self):
        group=PACK/'oct18_five'
        raw=(group/'capture.json').read_bytes()
        self.capture=json.loads(raw);self.pin=hashlib.sha256(raw).hexdigest()
        self.sources=json.loads((group/'sources.json').read_bytes())
        self.paths=json.loads((group/'public_paths_v1.json').read_bytes())

    def run_analysis(self):
        return analyze(self.capture,self.sources,self.paths,expected_count=5,input_pin=self.pin)

    def test_apr_no_closed_bar_is_unknown_not_false_or_zero(self):
        result=self.run_analysis();row=next(r for r in result['rows'] if r['symbol']=='APRUSDT')
        self.assertEqual(row['observation_state'],'NO_PRE_EXIT_CLOSED_5M')
        self.assertIsNone(row['public_base_reentry_at_closed_close'])
        self.assertIsNone(row['public_original_stop_breached_at_closed_close'])
        self.assertIsNone(row['public_fully_held_bar_adverse_extreme_r'])
        self.assertEqual(result['groups']['actual_demo_stop']['no_pre_exit_closed_5m'],1)
        self.assertEqual(result['groups']['actual_demo_stop']['count'],3)

    def test_both_winning_controls_remain(self):
        rows=self.run_analysis()['rows']
        self.assertEqual({r['symbol'] for r in rows if r['outcome']=='profit_lock'},{'ZECUSDT','USUSDT'})

    def test_observable_trade_cannot_be_marked_unknown(self):
        row=next(r for r in self.paths['owners'] if r['source'] is not None)
        row.update(observation_state='NO_PRE_EXIT_CLOSED_5M',source=None)
        with self.assertRaisesRegex(ValueError,'invalid_no_closed_bar'):self.run_analysis()

    def test_censored_exit_clock_cannot_change(self):
        row=next(r for r in self.paths['owners'] if r.get('observation_state'))
        row['exit_time_ms']+=1
        with self.assertRaisesRegex(ValueError,'invalid_no_closed_bar'):self.run_analysis()

    def test_no_future_straddling_source_allowed_as_unknown(self):
        row=next(r for r in self.paths['owners'] if r.get('observation_state'))
        row['source']=copy.deepcopy(next(r['source'] for r in self.paths['owners'] if r['source']))
        with self.assertRaisesRegex(ValueError,'invalid_no_closed_bar'):self.run_analysis()

    def test_missing_owner_is_not_silently_dropped(self):
        self.paths['owners'].pop()
        with self.assertRaisesRegex(ValueError,'complete_forward_epoch'):self.run_analysis()


if __name__=='__main__':unittest.main()
