import copy
import json
from pathlib import Path
import unittest

from tools.analyze_successor_post_clock_public_paths_20261017 import analyze, held_bar_slices

PACK=Path(__file__).resolve().parents[1]/'data_lake/research/successor_post_clock_epoch_20261017_v1'


class PublicPathEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.epoch=json.loads((PACK/'capture_v1.json').read_text())
        self.sources=json.loads((PACK/'original_sources_v1.json').read_text())
        self.paths=json.loads((PACK/'public_paths_v1.json').read_text())

    def test_stops_have_public_failure_but_reentry_is_not_a_universal_loser(self):
        result=analyze(self.epoch,self.sources,self.paths)
        self.assertEqual(result['groups']['actual_demo_stop']['public_closed_base_reentry'],4)
        self.assertEqual(result['groups']['actual_demo_positive_close']['public_closed_base_reentry'],1)
        a=next(r for r in result['rows'] if r['symbol']=='AUSDT')
        self.assertTrue(a['public_original_stop_breached_at_closed_close'])
        self.assertEqual(a['outcome'],'profit_lock')
        self.assertTrue(result['no_new_exit_rule_qualified'])
        self.assertTrue(next(r for r in result['rows'] if r['symbol']=='DUSKUSDT')['evaluation_eligible'] is False)

    def test_partial_epoch_refused(self):
        self.paths['owners'].pop()
        with self.assertRaisesRegex(ValueError,'complete_forward_epoch'):
            analyze(self.epoch,self.sources,self.paths)

    def test_duplicate_forward_owner_refused(self):
        self.paths['owners'][1]=copy.deepcopy(self.paths['owners'][0])
        with self.assertRaisesRegex(ValueError,'duplicate_forward_owner'):
            analyze(self.epoch,self.sources,self.paths)

    def test_wrong_exit_clock_refused(self):
        self.paths['owners'][0]['exit_time_ms']+=1
        with self.assertRaisesRegex(ValueError,'forward_identity_clock'):
            analyze(self.epoch,self.sources,self.paths)

    def test_entry_and_exit_straddling_extrema_excluded(self):
        bars=[dict(open_time=0,close_time=299999,high=100),
              dict(open_time=300000,close_time=599999,high=2),
              dict(open_time=600000,close_time=899999,high=1000)]
        closes,full=held_bar_slices(bars,5000,700000)
        self.assertEqual([b['close_time'] for b in closes],[299999,599999])
        self.assertEqual([b['high'] for b in full],[2])


if __name__=='__main__': unittest.main()
