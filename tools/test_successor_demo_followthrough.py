from copy import deepcopy
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.analyze_successor_demo_followthrough import analyze


class FollowthroughTests(TestCase):
    def fixture(self):
        root=Path(os.environ.get('SUCCESSOR_FOLLOWTHROUGH_FIXTURES',str(Path(__file__).resolve().parents[1]/'research_lab/reports')))
        return (json.loads((root/'successor_joint_original_sources_20261014_v1.json').read_bytes()),
                json.loads((root/'successor_demo_followthrough_inputs_20261014_v1.json').read_bytes()))

    def test_all_rows_and_unknowns_preserved(self):
        source,capture=self.fixture();before=deepcopy(capture);out=analyze(source,capture)
        self.assertEqual(before,capture);self.assertEqual(out['groups']['ALL']['count'],43)
        self.assertEqual(out['groups']['ALL']['complete_candle_coverage'],39)
        self.assertEqual(out['groups']['stop']['any_owned_closed_return_inside'],20)
        self.assertFalse(out['mark_price_path_available']);self.assertFalse(out['public_demo_basis_isolated'])
        self.assertTrue(out['post_entry_facts_not_entry_features'])

    def test_conflicting_duplicate_not_last_writer_wins(self):
        source,capture=self.fixture();bar=deepcopy(capture['symbols'][0]['rows'][0]);bar['high']+=.001
        capture['symbols'][0]['rows'].append(bar)
        with self.assertRaisesRegex(ValueError,'variant_conflict'):analyze(source,capture)

    def test_public_row_not_mislabeled_demo(self):
        source,capture=self.fixture();capture['symbols'][0]['rows'][0]['source']='public_ws'
        with self.assertRaisesRegex(ValueError,'identity'):analyze(source,capture)

    def test_torn_grid_not_interpolated(self):
        source,capture=self.fixture();capture['symbols'][0]['rows'][0]['open_time']+=1
        with self.assertRaisesRegex(ValueError,'grid'):analyze(source,capture)

    def test_future_close_does_not_become_owned_excursion(self):
        source,capture=self.fixture();before=analyze(source,capture)
        for item in capture['symbols']:
            if not item['rows']:continue
            bar=deepcopy(item['rows'][-1]);bar['open_time']=1899999900000
            bar['open_time']-=bar['open_time']%300000;bar['close_time']=bar['open_time']+299999
            bar.update(open=100,high=200,low=1,close=150);item['rows'].append(bar)
        self.assertEqual(before,analyze(source,capture))

    def test_closure_before_first_bar_not_labeled_held(self):
        source,capture=self.fixture();out=analyze(source,capture)
        early=[r for r in out['rows'] if r['first_next_close_phase']=='CLOSED_BEFORE_FIRST_NEXT_5M_CLOSE']
        self.assertEqual(len(early),1);self.assertEqual(early[0]['owned_closed_price_count'],0)
        self.assertIsNone(early[0]['first_observed_closed_return_inside'])

    def test_after_flat_receipt_not_given_hypothetical_exit_credit(self):
        source,capture=self.fixture()
        for item in capture['symbols']:
            for bar in item['rows']:bar['received_at']=1999999999
        out=analyze(source,capture)
        self.assertEqual(out['groups']['ALL']['return_known_before_flat'],0)
        self.assertEqual(out['groups']['ALL']['first_return_quote_minus_actual_gross'],'0')
        self.assertTrue(all(r['first_return_close_quote_gross_sensitivity'] is None for r in out['rows']))
