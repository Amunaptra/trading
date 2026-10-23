from copy import deepcopy
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_change_epochs import analyze,epoch


class EpochTests(TestCase):
    def fixture(self):
        root=Path(os.environ.get('SUCCESSOR_EPOCH_FIXTURES',str(Path(__file__).resolve().parents[1]/'research_lab/reports')))
        names=('successor_day_cash_execution_20261014_v1.json','successor_current_loss_delta_20261014T1740_v1.json',
            'profit_lock_fee_profile_live_proof_20261014_v1.json','commission_receive_window_live_proof_20261014_v2.json')
        return [json.loads((root/n).read_bytes()) for n in names]

    def test_closed_after_fix_does_not_mean_opened_after_fix(self):
        data=self.fixture();old=deepcopy(data);out=analyze(*data)
        self.assertEqual(data,old)
        self.assertEqual(out['groups']['ALL']['count'],49)
        self.assertEqual(out['groups']['ALL']['net'],'-18.27831501')
        self.assertEqual(out['groups']['closed:AFTER_READ_RELOAD']['count'],10)
        self.assertEqual(out['groups']['opened:AFTER_READ_RELOAD']['count'],5)
        self.assertEqual(out['groups']['opened:AFTER_READ_RELOAD']['outcomes'],{'stop':5})

    def test_inherited_winners_not_credited_as_new_signal_success(self):
        out=analyze(*self.fixture())
        self.assertEqual(out['groups']['source:BEFORE_FEE_FIX']['count'],3)
        self.assertEqual(out['groups']['source:BEFORE_FEE_FIX']['net'],'3.43101301')
        self.assertEqual(out['groups']['short:source:FEE_FIXED_BEFORE_READ_RELOAD']['net'],'-2.21194122')
        self.assertFalse(out['post_change_performance_proves_causality'])

    def test_epoch_boundaries_are_original_times(self):
        self.assertEqual(epoch(99,100,200),'BEFORE_FEE_FIX')
        self.assertEqual(epoch(100,100,200),'FEE_FIXED_BEFORE_READ_RELOAD')
        self.assertEqual(epoch(200,100,200),'AFTER_READ_RELOAD')

    def test_identity_or_cash_corruption_not_repaired(self):
        review,snapshot,fee,read=self.fixture();review['rows'][0]['net']='0'
        with self.assertRaisesRegex(ValueError,'cash_identity'):analyze(review,snapshot,fee,read)
        review,snapshot,fee,read=self.fixture();cid=review['rows'][0]['candidate']
        snapshot['new_owners'][cid]['intent']['successor_signal_plan']['symbol']='WRONGUSDT'
        with self.assertRaisesRegex(ValueError,'source_identity'):analyze(review,snapshot,fee,read)

    def test_duplicates_or_future_closures_cannot_pad_population(self):
        review,snapshot,fee,read=self.fixture();review['rows'].append(deepcopy(review['rows'][0]));review['actual_new_count']+=1
        with self.assertRaisesRegex(ValueError,'duplicate'):analyze(review,snapshot,fee,read)
        review,snapshot,fee,read=self.fixture();review['rows'][0]['closed_at']='2099-01-01T00:00:00+00:00'
        with self.assertRaisesRegex(ValueError,'future_closure'):analyze(review,snapshot,fee,read)
