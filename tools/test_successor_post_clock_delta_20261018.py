import copy
import json
import os
from pathlib import Path
import unittest
from tools.analyze_successor_post_clock_delta_20261018 import audit
from tools.analyze_successor_post_clock_epoch_20261017 import analyze
from tools.analyze_successor_post_clock_sources_20261017 import analyze as source_analysis


class DeltaEvidenceTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]
        stage=os.environ.get('SUCCESSOR_DELTA_STAGE')
        if stage:
            base=Path(stage);old=base/'baseline.json';current=base/'capture.json'
        else:
            old=root/'data_lake/research/successor_post_clock_epoch_20261017_v1/capture_v1.json'
            base=root/'data_lake/research/successor_post_clock_delta_20261018_v1'
            current=base/'followup_20261018_v1.json'
        self.old=json.loads(old.read_text());self.current=json.loads(current.read_text())
        self.subset=json.loads((base/'delta_closed_capture_v1.json').read_text())
        self.sources=json.loads((base/'original_sources_v1.json').read_text())

    def test_complete_delta_cash_and_old_incident_preserved(self):
        r=audit(self.old,self.current)
        self.assertEqual((r['all_owners'],r['new_owner_count'],r['new_closed_summary']['count']),(16,8,5))
        self.assertEqual(r['new_closed_summary']['net_excluding_funding'],'6.29982057')
        self.assertEqual(r['all_closed_clean']['net_excluding_funding'],'3.41681014')
        self.assertEqual(r['all_closed_excluded']['net_excluding_funding'],'2.38447279')
        self.assertEqual(r['state_counts'],{'CLOSED':13,'FILLED':2,'EXPIRED_UNSENT':1})

    def test_prior_owners_cannot_disappear(self):
        self.current['owners']=self.current['owners'][1:]
        with self.assertRaisesRegex(ValueError,'previous_owners'):audit(self.old,self.current)

    def test_old_financial_label_cannot_change(self):
        self.current['owners'][0]['canonical']['evaluation_eligible']=False
        with self.assertRaisesRegex(ValueError,'financial_drift'):audit(self.old,self.current)

    def test_new_stop_quantity_drift_rejected(self):
        item=next(r for r in self.current['owners'] if r['candidate']=='73ce9ffd2d99f5675f683a17ae6b3becadcabb7a92ef5e3671c54418cf114297')
        exits=item['owner'].get('exit_orders') or [item['owner']['exit_order']]
        exits[0]['executedQty']='1'
        with self.assertRaisesRegex(ValueError,'exit_quantity'):audit(self.old,self.current)

    def test_same_epoch_required(self):
        self.current['epoch_started_at_ms']+=1
        with self.assertRaisesRegex(ValueError,'same_forward_epoch'):audit(self.old,self.current)

    def test_explicit_count_does_not_weaken_default_eight(self):
        closed=dict(self.current,owners=[r for r in self.current['owners'] if r['state']=='CLOSED'])
        with self.assertRaisesRegex(ValueError,'population'):analyze(closed)
        self.assertEqual(analyze(closed,expected_count=13)['all_post_repair_account_cash']['count'],13)

    def test_all_five_source_predicates_and_drift(self):
        r=source_analysis(self.subset,self.sources,expected_count=5,input_pin=self.sources['input_sha256'])
        self.assertEqual(r['count'],5);self.assertEqual(r['outcomes'],{'tp1':2,'profit_lock':1,'stop':2})
        bad=copy.deepcopy(self.subset);bad['owners'][0]['owner']['signal_plan']['stop_price']='0.0001'
        with self.assertRaisesRegex(ValueError,'source_financial_geometry'):
            source_analysis(bad,self.sources,expected_count=5,input_pin=self.sources['input_sha256'])


if __name__=='__main__':unittest.main()
